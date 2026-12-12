import os
from contextlib import contextmanager

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from . import config  # loads the project environment before opening connections


@contextmanager
def connection(readonly=False):
    key = "MCP_DATABASE_URL" if readonly else "DATABASE_URL"
    url = os.getenv(key)
    if not url:
        raise RuntimeError(f"{key} is required")
    # The bundled Docker service binds IPv4 only. Avoid Windows' slow IPv6
    # localhost refusal on every connection while preserving remote hostnames.
    local = {"hostaddr": "127.0.0.1"} if conninfo_to_dict(url).get("host") == "localhost" else {}
    with psycopg.connect(url, **local, row_factory=dict_row, connect_timeout=3,
                         options="-c statement_timeout=10000" +
                         (" -c default_transaction_read_only=on" if readonly else "")) as conn:
        yield conn


def rows(sql, args=(), conn=None, readonly=False):
    if conn is not None:
        return conn.execute(sql, args).fetchall()
    with connection(readonly) as db:
        return db.execute(sql, args).fetchall()
