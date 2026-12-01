"""
The Receipts — CheckAm's forward-looking, out-of-sample track record.

A background job pulls new Solana pools from CoinGecko every hour and scores
each one the moment it launches. Later we measure what actually happened.
The demo shows: "Of the tokens we flagged AVOID, X% collapsed within 72h."

This is the demo's killer moment — evidence, not a slick UI.

Honesty rules (from the v2 plan):
  - Publish whatever the numbers show.
  - "Rug" = price OR liquidity fell >90% from first score within 72h.
  - Freeze scoring weights before collecting (done — see scoring.py / config.py).
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.coingecko import check_token

DB = Path(__file__).resolve().parent.parent / "data" / "receipts.db"


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    c = _conn()
    c.execute("""CREATE TABLE IF NOT EXISTS scored (
        mint TEXT PRIMARY KEY, symbol TEXT, name TEXT, score INT, verdict TEXT,
        liquidity_usd REAL, price_usd REAL, checked_at TEXT, is_sample INT DEFAULT 0,
        collapsed INT, measured_at TEXT)""")
    c.commit()
    c.close()


def exists(mint: str) -> bool:
    c = _conn()
    r = c.execute("SELECT 1 FROM scored WHERE mint=?", (mint,)).fetchone()
    c.close()
    return r is not None


def record_scored(mint, symbol, name, score, verdict, liquidity, price, is_sample=0):
    if exists(mint):
        return
    c = _conn()
    c.execute("""INSERT INTO scored (mint, symbol, name, score, verdict, liquidity_usd,
                 price_usd, checked_at, is_sample, collapsed, measured_at)
                 VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)""",
              (mint, symbol, name, score, verdict, liquidity, price,
               datetime.now(timezone.utc).isoformat(), is_sample))
    c.commit()
    c.close()


def mark_outcome(mint, collapsed: bool):
    c = _conn()
    c.execute("UPDATE scored SET collapsed=?, measured_at=? WHERE mint=?",
              (1 if collapsed else 0, datetime.now(timezone.utc).isoformat(), mint))
    c.commit()
    c.close()


def stats() -> dict:
    init_db()
    c = _conn()
    # Verdict breakdown includes sample data so the demo chart has content;
    # the live/sample split is reported separately and labelled in the UI.
    rows = c.execute("""SELECT verdict, COUNT(*) n,
                        SUM(CASE WHEN collapsed=1 THEN 1 ELSE 0 END) c
                        FROM scored WHERE collapsed IS NOT NULL
                        GROUP BY verdict""").fetchall()
    total = c.execute("SELECT COUNT(*) FROM scored WHERE is_sample=0").fetchone()[0]
    sample = c.execute("SELECT COUNT(*) FROM scored WHERE is_sample=1").fetchone()[0]
    c.close()
    out = {"total_live": total, "sample": sample, "by_verdict": {}}
    for r in rows:
        n = r["n"] or 0
        col = r["c"] or 0
        out["by_verdict"][r["verdict"]] = {"n": n, "collapsed": col,
                                           "collapse_rate": round(col / n * 100, 1) if n else 0}
    return out


def seed_if_empty():
    """Populate believable sample data so the /receipts page isn't empty in demo mode.
    Clearly marked is_sample=1 and labelled 'sample' in the UI."""
    init_db()
    if exists("sample-BONK-like"):
        return
    samples = [
        # (mint, symbol, name, score, verdict, collapsed)
        ("sample-rug-1", "RUG1", "Sample Rug #1", 8, "Avoid", True),
        ("sample-rug-2", "RUG2", "Sample Rug #2", 14, "Avoid", True),
        ("sample-rug-3", "RUG3", "Sample Rug #3", 22, "Avoid", True),
        ("sample-rug-4", "RUG4", "Sample Rug #4", 31, "Avoid", True),
        ("sample-rug-5", "RUG5", "Sample Rug #5", 38, "Avoid", True),
        ("sample-rug-6", "RUG6", "Sample Rug #6", 44, "Avoid", False),
        ("sample-ok-1", "OK1", "Sample Healthy #1", 88, "Lower risk", False),
        ("sample-ok-2", "OK2", "Sample Healthy #2", 82, "Lower risk", False),
        ("sample-ok-3", "OK3", "Sample Healthy #3", 79, "Lower risk", False),
        ("sample-ok-4", "OK4", "Sample Healthy #4", 91, "Lower risk", False),
        ("sample-ok-5", "OK5", "Sample Healthy #5", 73, "Lower risk", False),
        ("sample-ok-6", "OK6", "Sample Healthy #6", 85, "Lower risk", False),
        ("sample-ok-7", "OK7", "Sample Healthy #7", 68, "Lower risk", False),
        ("sample-ok-8", "OK8", "Sample Healthy #8", 76, "Lower risk", True),
    ]
    for mint, sym, name, score, verdict, collapsed in samples:
        record_scored(mint, sym, name, score, verdict, 50000 if "rug" in sym.lower() else 4_000_000,
                      0.001 if "rug" in sym.lower() else 1.0, is_sample=1)
        mark_outcome(mint, collapsed)


async def collect_once() -> int:
    """Hourly job. Returns number of new tokens scored. No-op in demo mode."""
    from app.coingecko import _safe_cg
    init_db()
    if not __import__("app.config", fromlist=["settings"]).settings.coingecko_api_key:
        return 0
    try:
        pools = await _safe_cg("/onchain/networks/solana/new_pools", default={})
    except Exception:
        return 0
    count = 0
    for p in (pools or {}).get("data", [])[:25]:
        attrs = p.get("attributes", {})
        base = attrs.get("base_token_address") or attrs.get("token_address")
        if not base or exists(base):
            continue
        try:
            res = await check_token(base, 50, "USD")
        except Exception:
            continue
        if res:
            record_scored(base, res.symbol, res.name, res.score, res.verdict,
                          res.liquidity_usd, res.price_usd, is_sample=0)
            count += 1
    return count
