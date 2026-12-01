"""
The Receipts — CheckAm's forward-looking, out-of-sample track record.

Every token is scored the moment we first see it, with frozen weights
(SCORING_VERSION). Afterwards we watch what actually happens and publish
the result per verdict — including where we were wrong.

Cohorts
  new       — systematic sample: the newest Solana pools, every 15 minutes
  trending  — every token that enters CoinGecko's Solana trending pools (hourly)

Definition of a rug (fixed up front, never changed):
  price OR liquidity falls 90%+ below its value at the moment we scored it,
  within 72 hours. Survives 72h without that -> "held up".
  Tokens that vanish from CoinGecko data are "unresolved" and excluded
  from the rates (counted and shown separately).
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.coingecko import _safe_cg, check_token
from app.config import settings

DB = Path(__file__).resolve().parent.parent / "data" / "receipts.db"
SCORING_VERSION = "v2.1"
RUG_DROP = 0.10          # value falls to <=10% of first-scored value
WINDOW_H = 72
NEW_PER_RUN = 12         # newest pools scored every 15 minutes
VERDICTS = ("Lower risk", "Risky", "Avoid")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    c = _conn()
    cols = {r[1] for r in c.execute("PRAGMA table_info(scored)").fetchall()}
    if cols and "cohort" not in cols:          # v1 schema (sample data only) -> rebuild
        c.execute("DROP TABLE scored")
    c.execute("""CREATE TABLE IF NOT EXISTS scored (
        mint TEXT PRIMARY KEY, symbol TEXT, name TEXT, cohort TEXT,
        pool_address TEXT, pool_created_at TEXT,
        score INT, verdict TEXT, liquidity_usd REAL, price_usd REAL,
        flags_json TEXT, scoring_version TEXT, checked_at TEXT, is_sample INT DEFAULT 0,
        outcome TEXT DEFAULT 'pending',          -- pending | rugged | held | unresolved
        outcome_at TEXT, min_price_ratio REAL, min_liq_ratio REAL,
        last_price REAL, last_liq REAL, last_seen_at TEXT, misses INT DEFAULT 0)""")
    c.commit()
    c.close()


def exists(mint: str) -> bool:
    c = _conn()
    r = c.execute("SELECT 1 FROM scored WHERE mint=?", (mint,)).fetchone()
    c.close()
    return r is not None


def record_scored(res, cohort: str, pool_address: str = "", pool_created_at: str = "",
                  is_sample: int = 0):
    if exists(res.address):
        return
    flags = [{"s": f.status, "l": f.label} for f in res.flags if f.status in ("bad", "warn")]
    c = _conn()
    c.execute("""INSERT INTO scored (mint, symbol, name, cohort, pool_address, pool_created_at,
                 score, verdict, liquidity_usd, price_usd, flags_json, scoring_version,
                 checked_at, is_sample, min_price_ratio, min_liq_ratio, last_price, last_liq,
                 last_seen_at)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1.0,1.0,?,?,?)""",
              (res.address, res.symbol, res.name, cohort, pool_address, pool_created_at,
               res.score, res.verdict, res.liquidity_usd, res.price_usd, json.dumps(flags),
               SCORING_VERSION, _now().isoformat(), is_sample,
               res.price_usd, res.liquidity_usd, _now().isoformat()))
    c.commit()
    c.close()


# ----------------------------- collection -----------------------------
def _base_mint(pool: dict) -> str | None:
    try:
        return pool["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
    except (KeyError, TypeError, IndexError):
        return None


async def _score_pools(pools: list, cohort: str, limit: int) -> int:
    count = 0
    for p in pools:
        if count >= limit:
            break
        mint = _base_mint(p)
        if not mint or exists(mint):
            continue
        try:
            res = await check_token(mint, 50, "USD")
        except Exception as e:
            print(f"[receipts] score failed {mint[:8]}: {e}")
            continue
        if res and res.source == "live" and res.price_usd > 0:
            a = p.get("attributes", {})
            record_scored(res, cohort, a.get("address", ""), a.get("pool_created_at", ""))
            count += 1
    return count


async def collect_new() -> int:
    """Every 15 min: score the newest pools (systematic sample of launches)."""
    init_db()
    if not settings.coingecko_api_key:
        return 0
    data = await _safe_cg("/onchain/networks/solana/new_pools", {"page": 1}, {})
    n = await _score_pools((data or {}).get("data", []), "new", NEW_PER_RUN)
    print(f"[receipts] new cohort +{n}")
    return n


async def collect_trending() -> int:
    """Hourly: score any token newly entering Solana trending pools."""
    init_db()
    if not settings.coingecko_api_key:
        return 0
    data = await _safe_cg("/onchain/networks/solana/trending_pools", {"page": 1}, {})
    n = await _score_pools((data or {}).get("data", []), "trending", 20)
    print(f"[receipts] trending cohort +{n}")
    return n


async def collect_once() -> int:  # back-compat
    return await collect_new() + await collect_trending()


# ----------------------------- outcomes -----------------------------
async def measure_outcomes() -> dict:
    """Hourly: track every pending token; resolve as rugged / held / unresolved."""
    init_db()
    if not settings.coingecko_api_key:
        return {}
    c = _conn()
    rows = c.execute("""SELECT mint, price_usd, liquidity_usd, checked_at, min_price_ratio,
                        min_liq_ratio, misses FROM scored
                        WHERE is_sample=0 AND outcome='pending'""").fetchall()
    c.close()
    resolved = {"rugged": 0, "held": 0, "unresolved": 0, "checked": 0}
    for i in range(0, len(rows), 30):
        batch = rows[i:i + 30]
        data = await _safe_cg("/onchain/networks/solana/tokens/multi/" + ",".join(r["mint"] for r in batch),
                              default=None)
        if data is None:
            continue  # API hiccup: try again next hour, never guess
        seen = {d["attributes"]["address"]: d["attributes"] for d in data.get("data", [])}
        c = _conn()
        for r in batch:
            age_h = (_now() - datetime.fromisoformat(r["checked_at"])).total_seconds() / 3600
            a = seen.get(r["mint"])
            outcome = None
            if a:
                resolved["checked"] += 1
                price = float(a.get("price_usd") or 0)
                liq = a.get("total_reserve_in_usd")
                pr = price / r["price_usd"] if r["price_usd"] else 1.0
                lr = (float(liq) / r["liquidity_usd"]) if (liq is not None and r["liquidity_usd"]) else None
                mpr = min(r["min_price_ratio"] or 1.0, pr)
                mlr = min(r["min_liq_ratio"] or 1.0, lr) if lr is not None else r["min_liq_ratio"]
                if mpr <= RUG_DROP or (mlr is not None and mlr <= RUG_DROP):
                    outcome = "rugged"
                elif age_h >= WINDOW_H:
                    outcome = "held"
                c.execute("""UPDATE scored SET min_price_ratio=?, min_liq_ratio=?, last_price=?,
                             last_liq=?, last_seen_at=?, misses=0 WHERE mint=?""",
                          (mpr, mlr, price, float(liq) if liq is not None else None,
                           _now().isoformat(), r["mint"]))
            else:
                c.execute("UPDATE scored SET misses=misses+1 WHERE mint=?", (r["mint"],))
                if age_h >= WINDOW_H:
                    outcome = "unresolved"
            if outcome:
                resolved[outcome] += 1
                c.execute("UPDATE scored SET outcome=?, outcome_at=? WHERE mint=?",
                          (outcome, _now().isoformat(), r["mint"]))
        c.commit()
        c.close()
    print(f"[receipts] measured {resolved}")
    return resolved


# ----------------------------- stats -----------------------------
def stats() -> dict:
    init_db()
    c = _conn()
    live = c.execute("SELECT COUNT(*) FROM scored WHERE is_sample=0").fetchone()[0]
    use_sample = 1 if live == 0 else 0      # samples ONLY when there is no live data at all
    first = c.execute("SELECT MIN(checked_at) FROM scored WHERE is_sample=?", (use_sample,)).fetchone()[0]
    out = {"mode": "sample" if use_sample else "live", "scoring_version": SCORING_VERSION,
           "rug_definition": "Price or liquidity fell 90%+ below its value at scoring time, within 72 hours.",
           "tracking_since": first, "total_scored": 0, "pending": 0, "unresolved": 0,
           "by_verdict": {}, "by_cohort": {}, "recent": []}
    for cohort in ("all", "new", "trending"):
        where = "is_sample=?" + ("" if cohort == "all" else " AND cohort=?")
        args = (use_sample,) if cohort == "all" else (use_sample, cohort)
        bucket = {}
        for v in VERDICTS:
            r = c.execute(f"""SELECT COUNT(*) n,
                    SUM(outcome='rugged') rugged, SUM(outcome='held') held,
                    SUM(outcome='pending') pending, SUM(outcome='unresolved') unresolved
                    FROM scored WHERE {where} AND verdict=?""", (*args, v)).fetchone()
            resolved = (r["rugged"] or 0) + (r["held"] or 0)
            bucket[v] = {"n": r["n"] or 0, "rugged": r["rugged"] or 0, "held": r["held"] or 0,
                         "pending": r["pending"] or 0, "unresolved": r["unresolved"] or 0,
                         "resolved": resolved,
                         "rug_rate": round((r["rugged"] or 0) / resolved * 100, 1) if resolved else None}
        if cohort == "all":
            out["by_verdict"] = bucket
            out["total_scored"] = sum(b["n"] for b in bucket.values())
            out["pending"] = sum(b["pending"] for b in bucket.values())
            out["unresolved"] = sum(b["unresolved"] for b in bucket.values())
        else:
            out["by_cohort"][cohort] = bucket
    for r in c.execute("""SELECT symbol, mint, cohort, score, verdict, outcome, checked_at,
                          min_price_ratio FROM scored WHERE is_sample=?
                          ORDER BY checked_at DESC LIMIT 25""", (use_sample,)).fetchall():
        out["recent"].append(dict(r))
    c.close()
    # back-compat keys for the current /receipts page
    out["total_live"] = live
    out["sample"] = out["total_scored"] if use_sample else 0
    for v, b in out["by_verdict"].items():
        b["collapsed"] = b["rugged"]
        b["collapse_rate"] = b["rug_rate"] or 0
    return out


def seed_if_empty():
    """Demo mode only: clearly-labelled sample rows so /receipts isn't blank offline.
    Never shown once a single live row exists (see stats())."""
    init_db()
    if settings.coingecko_api_key or exists("sample-ok-1"):
        return
    samples = [("sample-rug-1", "RUG1", 8, "Avoid", "rugged"), ("sample-rug-2", "RUG2", 14, "Avoid", "rugged"),
               ("sample-rug-3", "RUG3", 22, "Avoid", "rugged"), ("sample-rug-4", "RUG4", 31, "Avoid", "rugged"),
               ("sample-rug-5", "RUG5", 38, "Avoid", "held"), ("sample-risky-1", "MID1", 48, "Risky", "rugged"),
               ("sample-risky-2", "MID2", 55, "Risky", "held"), ("sample-ok-1", "OK1", 88, "Lower risk", "held"),
               ("sample-ok-2", "OK2", 82, "Lower risk", "held"), ("sample-ok-3", "OK3", 76, "Lower risk", "rugged")]
    c = _conn()
    t = (_now() - timedelta(days=4)).isoformat()
    for mint, sym, score, verdict, outcome in samples:
        c.execute("""INSERT OR IGNORE INTO scored (mint, symbol, name, cohort, score, verdict,
                     liquidity_usd, price_usd, scoring_version, checked_at, is_sample, outcome)
                     VALUES (?,?,?,?,?,?,?,?,?,?,1,?)""",
                  (mint, sym, f"Sample {sym}", "new", score, verdict, 20000, 0.001,
                   SCORING_VERSION, t, outcome))
    c.commit()
    c.close()


def purge_samples():
    """Called when live mode starts: sample rows must never mix with real evidence."""
    init_db()
    c = _conn()
    c.execute("DELETE FROM scored WHERE is_sample=1")
    c.commit()
    c.close()
