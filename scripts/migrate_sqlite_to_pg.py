"""Copy Receipts evidence from local SQLite (data/receipts.db) into Postgres (Neon).
Usage:  DATABASE_URL=postgresql://... python3 scripts/migrate_sqlite_to_pg.py
Idempotent: rows already in Postgres are left untouched (ON CONFLICT DO NOTHING)."""
import os, sqlite3, sys
from pathlib import Path
import psycopg

ROOT = Path(__file__).resolve().parent.parent
url = os.environ.get("DATABASE_URL", "")
if not url.startswith(("postgres://", "postgresql://")):
    sys.exit("Set DATABASE_URL to the Postgres connection string.")
src = sqlite3.connect(ROOT / "data" / "receipts.db"); src.row_factory = sqlite3.Row
rows = [dict(r) for r in src.execute("SELECT * FROM scored WHERE is_sample=0")]
meta = [dict(r) for r in src.execute("SELECT * FROM meta")] if src.execute(
    "SELECT name FROM sqlite_master WHERE name='meta'").fetchone() else []
print(f"local SQLite: {len(rows)} live rows")

sys.path.insert(0, str(ROOT)); os.environ["DATABASE_URL"] = url
from app.receipts import init_db  # creates tables in Postgres if needed
init_db()
with psycopg.connect(url, prepare_threshold=None) as dst:
    before = dst.execute("SELECT COUNT(*) FROM scored WHERE is_sample=0").fetchone()[0]
    if rows:
        cols = list(rows[0].keys())
        sql = (f"INSERT INTO scored ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
               "ON CONFLICT (mint) DO NOTHING")
        with dst.cursor() as cur:
            cur.executemany(sql, [tuple(r[c] for c in cols) for r in rows])
    after = dst.execute("SELECT COUNT(*) FROM scored WHERE is_sample=0").fetchone()[0]
print(f"postgres: {before} -> {after} live rows (+{after - before})")
