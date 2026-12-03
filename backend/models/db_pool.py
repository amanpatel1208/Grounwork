import os
import threading
from typing import Optional

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

import backend.config  # noqa: F401 - ensures .env is loaded before reading DATABASE_URL

_pool_lock = threading.Lock()
_pool: Optional[ConnectionPool] = None


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL environment variable is not set")
    return url


def get_pool() -> ConnectionPool:
    """Return the process-wide psycopg ConnectionPool (autocommit off, dict rows)."""
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(
                conninfo=_database_url(),
                min_size=1,
                max_size=10,
                open=True,
                kwargs={"row_factory": dict_row, "autocommit": False},
            )
    return _pool


def close_pool() -> None:
    """Close and reset the connection pool (used on shutdown or in tests)."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None
