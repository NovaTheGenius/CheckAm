"""
Tiny database layer: Postgres in production (Neon on Vercel), SQLite locally.

Write SQL once with `?` placeholders; it is translated for Postgres. Rows
come back as dicts in both cases (access by column name, never by index).
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.config import settings

# Vercel's filesystem is read-only except /tmp (ephemeral) — only used until Postgres is connected.
SQLITE_PATH = (Path("/tmp/receipts.db") if settings.on_vercel
               else Path(__file__).resolve().parent.parent / "data" / "receipts.db")
IS_PG = settings.database_url.startswith(("postgres://", "postgresql://"))


def _pg_sql(sql: str) -> str:
    return sql.replace("?", "%s").replace(" REAL", " DOUBLE PRECISION")


class _Conn:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params: tuple = ()):
        if IS_PG:
            return self.raw.execute(_pg_sql(sql), params)
        return self.raw.execute(sql, params)

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        r = self.execute(sql, params).fetchone()
        return dict(r) if r is not None else None

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.execute(sql, params).fetchall()]


@contextmanager
def connect():
    if IS_PG:
        import psycopg
        from psycopg.rows import dict_row
        # prepare_threshold=None: safe behind Neon's pgbouncer pooler
        raw = psycopg.connect(settings.database_url, row_factory=dict_row,
                              connect_timeout=10, prepare_threshold=None)
    else:
        SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(SQLITE_PATH, timeout=10)
        raw.row_factory = sqlite3.Row
    try:
        yield _Conn(raw)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def backend() -> str:
    return "postgres" if IS_PG else "sqlite"
