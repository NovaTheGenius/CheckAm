"""
The Receipts — CheckAm's forward-looking, out-of-sample track record.

Every token is scored the moment we first see it, with frozen weights
(SCORING_VERSION). Afterwards we watch what actually happens and publish
the result per verdict — including where we were wrong.

Cohorts
  new       — systematic sample: the newest Solana pools, every 15 minutes
  trending  — every token that enters CoinGecko's Solana trending pools (hourly)

Definition of a rug (rule v2, 4 Dec 2026, set before any rate was published):
  within 72 hours of scoring, the price falls 90%+ below its value at scoring time,
  OR liquidity falls 90%+ AND the price falls 50%+.
  Survives 72h without that -> "held up".
  Why the price confirmation: a pool's liquidity can read ~0 while the token is fine
  (pump.fun migration to a new pool; CoinGecko reserve glitches). Rule v1 counted
  those as rugs; apply_rug_rule_v2() re-checks those records once.
  Tokens that vanish from CoinGecko data are "unresolved" and excluded
  from the rates (counted and shown separately).
"""
import json
from datetime import datetime, timedelta, timezone

from app.coingecko import _safe_cg, check_token
from app.config import settings
from app.db import IS_PG, connect
from app.scoring import clean_text
SCORING_VERSION = "v2.2"
VERSIONS = ("v2.2", "v2.1")
CASE_MIN_LIQ = 1_000                 # "called it / missed it" lists only show pools this size or bigger          # newest first; every call keeps the version it was made with
VERSION_NOTES = {
    "v2.2": {"date": "5 Dec 2026", "changes": [
        "Brand-new pools (under 24 hours) can no longer rate Lower risk, however much liquidity they show.",
        "Pools with under $1,000 of liquidity are always Avoid.",
        "Tickers with hidden or look-alike characters are always Avoid.",
        "A pump.fun token that Jupiter can't quote a sale for is 'unverified', not a honeypot. "
        "pump.fun's launch curve always lets you sell.",
        "Patch, same day: that rule now covers every launchpad curve (Raydium LaunchLab, Meteora and others), "
        "and a token that 5+ wallets sold on-chain in the last 24h is never called a honeypot. "
        "No v2.2 call had been affected."]},
    "v2.1": {"date": "4 Dec 2026", "found": [
        "Among brand-new pools, tokens it rated Lower risk rugged about half the time, because a big pool "
        "on day one looked safe. That's a classic setup: seed a big pool, then pull it.",
        "Two pools holding $2 and $29 still scored 60 and 70.",
        "Up to 637 tokens were wrongly flagged as honeypots (596 of them pump.fun launches), because Jupiter "
        "can't quote a sale on launchpad venues.",
        "Tickers with hidden or look-alike characters weren't penalised. Only 4 such calls, but 3 rugged, "
        "and these tricks have no honest use."]},
}
RUG_DROP = 0.10          # value falls to <=10% of first-scored value
LIQ_PRICE_CONFIRM = 0.50  # a liquidity-only collapse must come with a 50%+ price drop
RUG_RULE = "v2"
RUG_RULE_DATE = "4 Dec 2026"


def is_rug(min_price_ratio, min_liq_ratio) -> bool:
    mpr = 1.0 if min_price_ratio is None else min_price_ratio
    if mpr <= RUG_DROP:
        return True
    return min_liq_ratio is not None and min_liq_ratio <= RUG_DROP and mpr <= LIQ_PRICE_CONFIRM
WINDOW_H = 72
NEW_PER_RUN = 12         # newest pools scored every 15 minutes
VERDICTS = ("Lower risk", "Risky", "Avoid")


def _now() -> datetime:
    return datetime.now(timezone.utc)


SCHEMA = """CREATE TABLE IF NOT EXISTS scored (
    mint TEXT PRIMARY KEY, symbol TEXT, name TEXT, cohort TEXT,
    pool_address TEXT, pool_created_at TEXT,
    score INTEGER, verdict TEXT, liquidity_usd REAL, price_usd REAL,
    flags_json TEXT, scoring_version TEXT, checked_at TEXT, is_sample INTEGER DEFAULT 0,
    outcome TEXT DEFAULT 'pending',          -- pending | rugged | held | unresolved
    outcome_at TEXT, min_price_ratio REAL, min_liq_ratio REAL,
    last_price REAL, last_liq REAL, last_seen_at TEXT, misses INTEGER DEFAULT 0)"""
META = "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)"
_ready = False


def init_db():
    global _ready
    if _ready:
        return
    with connect() as c:
        if not IS_PG:   # one-time local migration from the v1 SQLite schema
            cols = {r["name"] for r in c.all("PRAGMA table_info(scored)")}
            if cols and "cohort" not in cols:
                c.execute("DROP TABLE scored")
        c.execute(SCHEMA.replace("-- pending | rugged | held | unresolved", ""))
        c.execute(META)
        c.execute("CREATE INDEX IF NOT EXISTS scored_outcome ON scored (is_sample, outcome)")
    _ready = True
    apply_rug_rule_v2()


def apply_rug_rule_v2() -> dict:
    """One-time, idempotent: re-check calls marked 'rugged' under rule v1. Any that
    don't meet rule v2 go back to 'pending'; the next measurement run settles them
    (held up after 72h, or rugged if they collapse later). The result is recorded
    in meta so the Receipts page can disclose it."""
    done = _meta_get("rug_rule_v2")
    if done:
        return json.loads(done)
    with connect() as c:
        rows = c.all("""SELECT mint, symbol, min_price_ratio, min_liq_ratio FROM scored
                        WHERE is_sample=0 AND outcome='rugged'""")
        flipped = [r for r in rows if not is_rug(r["min_price_ratio"], r["min_liq_ratio"])]
        for r in flipped:
            c.execute("UPDATE scored SET outcome='pending', outcome_at=NULL WHERE mint=?", (r["mint"],))
    info = {"date": RUG_RULE_DATE, "rechecked": len(rows), "reclassified": len(flipped),
            "symbols": [r["symbol"] for r in flipped]}
    _meta_set("rug_rule_v2", json.dumps(info))
    print(f"[receipts] rug rule v2 applied: {info}", flush=True)
    return info


def exists(mint: str) -> bool:
    with connect() as c:
        return c.one("SELECT 1 AS x FROM scored WHERE mint=?", (mint,)) is not None


def record_scored(res, cohort: str, pool_address: str = "", pool_created_at: str = "",
                  is_sample: int = 0):
    flags = [{"s": f.status, "l": f.label} for f in res.flags if f.status in ("bad", "warn")]
    now = _now().isoformat()
    with connect() as c:   # ON CONFLICT DO NOTHING: safe if a scheduler fires twice
        c.execute("""INSERT INTO scored (mint, symbol, name, cohort, pool_address, pool_created_at,
                     score, verdict, liquidity_usd, price_usd, flags_json, scoring_version,
                     checked_at, is_sample, min_price_ratio, min_liq_ratio, last_price, last_liq,
                     last_seen_at)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1.0,1.0,?,?,?)
                     ON CONFLICT (mint) DO NOTHING""",
                  (res.address, res.symbol, res.name, cohort, pool_address, pool_created_at,
                   res.score, res.verdict, res.liquidity_usd, res.price_usd, json.dumps(flags),
                   SCORING_VERSION, now, is_sample, res.price_usd, res.liquidity_usd, now))


# ----------------------------- scheduler helpers -----------------------------
def _meta_get(k: str) -> str | None:
    with connect() as c:
        r = c.one("SELECT v FROM meta WHERE k=?", (k,))
    return r["v"] if r else None


def _meta_set(k: str, v: str):
    with connect() as c:
        c.execute("INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v=excluded.v", (k, v))


def due(job: str, every_s: int) -> bool:
    last = _meta_get(f"last_{job}")
    return not last or (_now() - datetime.fromisoformat(last)).total_seconds() >= every_s


def mark_ran(job: str):
    _meta_set(f"last_{job}", _now().isoformat())


def acquire_lock(ttl_s: int = 240) -> bool:
    """Atomic: succeeds only if no other run holds a fresh lock (prevents overlapping cron runs)."""
    init_db()
    now = _now()
    stale = (now - timedelta(seconds=ttl_s)).isoformat()
    with connect() as c:
        cur = c.execute("""INSERT INTO meta (k, v) VALUES ('lock', ?)
                           ON CONFLICT (k) DO UPDATE SET v=excluded.v WHERE meta.v < ?""",
                        (now.isoformat(), stale))
        return (cur.rowcount or 0) > 0


def release_lock():
    _meta_set("lock", "1970-01-01T00:00:00+00:00")


# ----------------------------- collection -----------------------------
def _base_mint(pool: dict) -> str | None:
    try:
        return pool["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
    except (KeyError, TypeError, IndexError):
        return None


async def _score_pools(pools: list, cohort: str, limit: int) -> int:
    import asyncio
    picks, seen = [], set()
    for p in pools:
        mint = _base_mint(p)
        if mint and mint not in seen and not exists(mint):
            seen.add(mint)
            picks.append(p)
        if len(picks) >= limit:
            break
    sem = asyncio.Semaphore(4)

    async def one(p):
        mint = _base_mint(p)
        async with sem:
            try:
                res = await check_token(mint, 50, "USD")
            except Exception as e:
                print(f"[receipts] score failed {mint[:8]}: {e}", flush=True)
                return 0
        if res and res.source == "live" and res.price_usd > 0:
            a = p.get("attributes", {})
            record_scored(res, cohort, a.get("address", ""), a.get("pool_created_at", ""))
            return 1
        return 0

    return sum(await asyncio.gather(*[one(p) for p in picks]))


async def collect_new() -> int:
    """Every 15 min: score the newest pools (systematic sample of launches)."""
    init_db()
    if not settings.coingecko_api_key:
        return 0
    data = await _safe_cg("/onchain/networks/solana/new_pools", {"page": 1}, {})
    n = await _score_pools((data or {}).get("data", []), "new", NEW_PER_RUN)
    print(f"[receipts] new cohort +{n}", flush=True)
    return n


async def collect_trending() -> int:
    """Hourly: score any token newly entering Solana trending pools."""
    init_db()
    if not settings.coingecko_api_key:
        return 0
    # Since 5 Dec: pages 1-2 of the 24h list + the 1h list (was page 1 only). More established
    # tokens per hour, same scoring. Duplicates are skipped by _score_pools.
    import asyncio
    lists = await asyncio.gather(
        _safe_cg("/onchain/networks/solana/trending_pools", {"page": 1}, {}),
        _safe_cg("/onchain/networks/solana/trending_pools", {"page": 2}, {}),
        _safe_cg("/onchain/networks/solana/trending_pools", {"page": 1, "duration": "1h"}, {}))
    pools = [p for d in lists for p in (d or {}).get("data", [])]
    n = await _score_pools(pools, "trending", 30)
    print(f"[receipts] trending cohort +{n}", flush=True)
    return n


async def collect_once() -> int:  # back-compat
    return await collect_new() + await collect_trending()


# ----------------------------- outcomes -----------------------------
async def measure_outcomes() -> dict:
    """Hourly: track every pending token; resolve as rugged / held / unresolved."""
    init_db()
    if not settings.coingecko_api_key:
        return {}
    with connect() as c:
        rows = c.all("""SELECT mint, price_usd, liquidity_usd, checked_at, min_price_ratio,
                        min_liq_ratio, misses FROM scored
                        WHERE is_sample=0 AND outcome='pending'""")
    import asyncio
    resolved = {"rugged": 0, "held": 0, "unresolved": 0, "checked": 0}
    batches = [rows[i:i + 30] for i in range(0, len(rows), 30)]
    sem = asyncio.Semaphore(8)

    async def fetch(batch):
        async with sem:
            return await _safe_cg("/onchain/networks/solana/tokens/multi/" +
                                  ",".join(r["mint"] for r in batch), default=None)
    results = await asyncio.gather(*[fetch(b) for b in batches])
    for batch, data in zip(batches, results):
        if data is None:
            continue  # API hiccup: try again next hour, never guess
        seen = {d["attributes"]["address"]: d["attributes"] for d in data.get("data", [])}
        with connect() as c:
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
                    if is_rug(mpr, mlr):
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
    print(f"[receipts] measured {resolved}", flush=True)
    return resolved


# ----------------------------- stats -----------------------------
def _bucket(c, where: str, args: tuple, cutoff: str) -> dict:
    bucket = {}
    for v in VERDICTS:
        r = c.one(f"""SELECT COUNT(*) AS n,
                SUM(CASE WHEN outcome='rugged' THEN 1 ELSE 0 END) AS rugged,
                SUM(CASE WHEN outcome='held' THEN 1 ELSE 0 END) AS held,
                SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN outcome='unresolved' THEN 1 ELSE 0 END) AS unresolved,
                SUM(CASE WHEN outcome='rugged' AND checked_at<=? THEN 1 ELSE 0 END) AS m_rugged,
                SUM(CASE WHEN outcome='held' AND checked_at<=? THEN 1 ELSE 0 END) AS m_held
                FROM scored WHERE {where} AND verdict=?""", (cutoff, cutoff, *args, v))
        rug, held = int(r["rugged"] or 0), int(r["held"] or 0)
        # Rates use ONLY calls whose full 72h window has closed. Rugs can settle early but
        # "held up" can only settle at 72h, so counting early rugs would inflate every rate.
        m_rug, m_held = int(r["m_rugged"] or 0), int(r["m_held"] or 0)
        resolved = m_rug + m_held
        bucket[v] = {"n": int(r["n"] or 0), "rugged": rug, "held": held,
                     "pending": int(r["pending"] or 0), "unresolved": int(r["unresolved"] or 0),
                     "resolved": resolved, "settled_rugged": m_rug, "settled_held": m_held,
                     "rug_rate": round(m_rug / resolved * 100, 1) if resolved else None}
    return bucket


def stats() -> dict:
    init_db()
    with connect() as c:
        live = c.one("SELECT COUNT(*) AS n FROM scored WHERE is_sample=0")["n"]
        use_sample = 1 if live == 0 else 0      # samples ONLY when there is no live data at all
        first = c.one("SELECT MIN(checked_at) AS t FROM scored WHERE is_sample=?", (use_sample,))["t"]
        cutoff = (_now() - timedelta(hours=WINDOW_H)).isoformat()
        out = {"mode": "sample" if use_sample else "live", "rate_basis": "calls whose 72h window has closed",
               "scoring_version": SCORING_VERSION,
               "rug_definition": ("Within 72 hours, the price fell 90%+ below its value at scoring time, "
                                  "or liquidity fell 90%+ and the price fell 50%+."),
               "rug_rule": RUG_RULE, "rug_rule_change": json.loads(_meta_get("rug_rule_v2") or "null"),
               "tracking_since": first, "total_scored": 0, "pending": 0, "unresolved": 0,
               "by_verdict": {}, "by_cohort": {}, "versions": [], "recent": [], "called": [], "missed": [],
               "last_collected": None}

        # Every version, each judged ONLY on the calls it made itself.
        for ver in VERSIONS:
            span = c.one("SELECT COUNT(*) AS n, MIN(checked_at) AS a, MAX(checked_at) AS b FROM scored "
                         "WHERE is_sample=? AND scoring_version=?", (use_sample, ver))
            if not span["n"] and ver != SCORING_VERSION:
                continue
            out["versions"].append({"version": ver, "current": ver == SCORING_VERSION, "n": int(span["n"] or 0),
                                    "from": span["a"], "to": span["b"], **VERSION_NOTES.get(ver, {}),
                                    "by_verdict": _bucket(c, "is_sample=? AND scoring_version=?",
                                                          (use_sample, ver), cutoff)})
        cur = out["versions"][0]
        out["by_verdict"] = cur["by_verdict"]          # headline = current model only
        out["current_since"] = cur["from"]
        for cohort in ("new", "trending"):
            out["by_cohort"][cohort] = _bucket(c, "is_sample=? AND scoring_version=? AND cohort=?",
                                               (use_sample, SCORING_VERSION, cohort), cutoff)
        everything = _bucket(c, "is_sample=?", (use_sample,), cutoff)
        out["total_scored"] = sum(b["n"] for b in everything.values())
        out["pending"] = sum(b["pending"] for b in everything.values())
        out["unresolved"] = sum(b["unresolved"] for b in everything.values())
        out["settled_total"] = sum(b["resolved"] for b in everything.values())

        cols = """symbol, mint, cohort, score, verdict, outcome, checked_at, outcome_at, min_price_ratio,
                  liquidity_usd, scoring_version"""
        out["recent"] = c.all(f"SELECT {cols} FROM scored WHERE is_sample=? ORDER BY checked_at DESC LIMIT 25",
                              (use_sample,))
        # Hits and misses, side by side. Misses are never hidden.
        # Same filter for both lists: pools of $1k+ at scoring time (a $2 pool "rugging" proves nothing).
        out["called"] = c.all(f"""SELECT {cols} FROM scored WHERE is_sample=? AND outcome='rugged'
                                 AND verdict='Avoid' AND liquidity_usd>=? ORDER BY outcome_at DESC LIMIT 8""",
                              (use_sample, CASE_MIN_LIQ))
        out["missed"] = c.all(f"""SELECT {cols} FROM scored WHERE is_sample=? AND outcome='rugged'
                                 AND verdict='Lower risk' AND liquidity_usd>=? ORDER BY outcome_at DESC LIMIT 8""",
                              (use_sample, CASE_MIN_LIQ))
        out["missed_total"] = c.one("""SELECT COUNT(*) AS n FROM scored WHERE is_sample=? AND outcome='rugged'
                                       AND verdict='Lower risk'""", (use_sample,))["n"]
        out["called_total"] = c.one("""SELECT COUNT(*) AS n FROM scored WHERE is_sample=? AND outcome='rugged'
                                       AND verdict='Avoid'""", (use_sample,))["n"]
        lc = c.one("SELECT v FROM meta WHERE k='last_new'")
        out["last_collected"] = lc["v"] if lc else None
    for k in ("recent", "called", "missed"):
        for r in out[k]:
            r["symbol"] = clean_text(r.get("symbol") or "")
    # back-compat keys
    out["total_live"] = live
    out["sample"] = out["total_scored"] if use_sample else 0
    for b in out["by_verdict"].values():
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
    t = (_now() - timedelta(days=4)).isoformat()
    with connect() as c:
        for mint, sym, score, verdict, outcome in samples:
            c.execute("""INSERT INTO scored (mint, symbol, name, cohort, score, verdict,
                         liquidity_usd, price_usd, scoring_version, checked_at, is_sample, outcome)
                         VALUES (?,?,?,?,?,?,?,?,?,?,1,?) ON CONFLICT (mint) DO NOTHING""",
                      (mint, sym, f"Sample {sym}", "new", score, verdict, 20000, 0.001,
                       SCORING_VERSION, t, outcome))


def purge_samples():
    """Live mode: sample rows must never mix with real evidence."""
    init_db()
    with connect() as c:
        c.execute("DELETE FROM scored WHERE is_sample=1")


async def run_scheduled() -> dict:
    """One tick for external schedulers (cron-job.org every 15 min + Vercel daily backup).
    Always scores new pools; trending + outcome measurement run at most hourly."""
    if not acquire_lock():
        return {"skipped": "another run in progress"}
    out = {}
    try:
        out["new"] = await collect_new()
        mark_ran("new")
        # At most one hourly job per tick (keeps each request short for external schedulers).
        if due("measure", 55 * 60):
            out["measured"] = await measure_outcomes()
            mark_ran("measure")
        elif due("trending", 55 * 60):
            out["trending"] = await collect_trending()
            mark_ran("trending")
    finally:
        release_lock()
    return out
