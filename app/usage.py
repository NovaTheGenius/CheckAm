"""Private usage counter: one number per surface per day (web, blink, telegram, wallet).

No IPs, no user IDs, no tokens: just counts, so we can say honestly how much CheckAm is used.
Never exposed publicly. Counting must never break or slow a check, so every error is swallowed.
"""
import asyncio
from datetime import datetime, timezone

from app.db import connect

SURFACES = ("web", "blink", "telegram", "wallet", "sharecard", "chat")


def _bump(surface: str) -> None:
    from app.receipts import init_db
    init_db()
    k = f"usage:{surface}:{datetime.now(timezone.utc):%Y-%m-%d}"
    with connect() as c:
        c.execute("""INSERT INTO meta (k, v) VALUES (?, '1')
                     ON CONFLICT (k) DO UPDATE SET v = CAST(CAST(meta.v AS INTEGER) + 1 AS TEXT)""", (k,))


async def count(surface: str) -> None:
    if surface not in SURFACES:
        return
    try:
        await asyncio.wait_for(asyncio.to_thread(_bump, surface), timeout=3)
    except Exception as e:
        print(f"[usage] skipped: {type(e).__name__}", flush=True)


def summary() -> dict:
    """{surface: {day: n}} plus totals. For our own reporting only."""
    with connect() as c:
        rows = c.all("SELECT k, v FROM meta WHERE k LIKE ?", ("usage:%",))
    out: dict = {"by_surface": {}, "by_day": {}, "total": 0}
    for r in rows:
        _, surface, day = r["k"].split(":", 2)
        n = int(r["v"])
        out["by_surface"][surface] = out["by_surface"].get(surface, 0) + n
        out["by_day"][day] = out["by_day"].get(day, 0) + n
        out["total"] += n
    return out
