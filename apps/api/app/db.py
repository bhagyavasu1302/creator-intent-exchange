"""Connection management and transactional SQL migrations."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

try:
    from psycopg_pool import ConnectionPool
except ModuleNotFoundError:
    ConnectionPool = None


def database_url() -> str:
    url = os.getenv("IX_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Set IX_DATABASE_URL to a PostgreSQL connection string")
    return url


@lru_cache(maxsize=1)
def connection_pool():
    if ConnectionPool is None:
        return None
    return ConnectionPool(
        database_url(),
        min_size=int(os.getenv("IX_DB_POOL_MIN", "1")),
        max_size=int(os.getenv("IX_DB_POOL_MAX", "10")),
        timeout=float(os.getenv("IX_DB_POOL_TIMEOUT", "5")),
        kwargs={"row_factory": dict_row},
        open=True,
    )


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    pool = connection_pool()
    if pool is None:
        with psycopg.connect(database_url(), row_factory=dict_row) as conn:
            yield conn
        return
    with pool.connection() as conn:
        yield conn


def close_pool() -> None:
    if connection_pool.cache_info().currsize:
        pool = connection_pool()
        if pool is not None:
            pool.close()
        connection_pool.cache_clear()


def migrate() -> None:
    directory = Path(__file__).resolve().parent / "schema"
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('intent-exchange-schema'))")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                   name TEXT PRIMARY KEY,
                   checksum TEXT NOT NULL,
                   applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
               )"""
        )
        applied = {
            row["name"]: row["checksum"]
            for row in conn.execute("SELECT name, checksum FROM schema_migrations")
        }
        for migration in sorted(directory.glob("*.sql")):
            source = migration.read_text(encoding="utf-8-sig")
            checksum = sha256(source.encode("utf-8")).hexdigest()
            if migration.name in applied:
                if applied[migration.name] != checksum:
                    raise RuntimeError(f"Applied migration changed: {migration.name}")
                continue
            conn.execute(source)
            conn.execute(
                "INSERT INTO schema_migrations (name, checksum) VALUES (%s, %s)",
                (migration.name, checksum),
            )


if __name__ == "__main__":
    migrate()
