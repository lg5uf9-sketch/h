"""Thin Postgres layer. Local Postgres+pgvector by default; set SIM6_DATABASE_URL to point at Supabase."""
from __future__ import annotations
import json, os, threading
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .config import CACHE, ROOT, SCHEMA


def dsn() -> str:
    if os.environ.get("SIM6_DATABASE_URL"):
        return os.environ["SIM6_DATABASE_URL"]
    import pixeltable_pgserver as pgserver
    srv = pgserver.get_server(CACHE / "pgdata", cleanup_mode=None)
    return srv.get_uri()


class DB:
    def __init__(self):
        self._lock = threading.RLock()
        self.conn = psycopg.connect(dsn(), autocommit=True, row_factory=dict_row)
        self.conn.execute(f"SET search_path TO {SCHEMA}, public")
        self.conn.execute("SET client_min_messages TO warning")

    def migrate(self):
        for f in sorted((ROOT / "migrations").glob("*.sql")):
            with self._lock:
                self.conn.execute(f.read_text())

    def q(self, sql, args=()):
        with self._lock:
            cur = self.conn.execute(sql, args)
            return cur.fetchall() if cur.description else []

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    def insert(self, table, **row):
        cols = list(row)
        vals = [Jsonb(v) if isinstance(v, (dict, list)) else (v.replace("\x00", "") if isinstance(v, str) else v) for v in row.values()]
        returning = " RETURNING id" if table not in ("runs", "embedding_cache") else ""
        r = self.q(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}){returning}", vals)
        return r[0]["id"] if r else None

    def update(self, table, id_, key="id", **row):
        sets = ",".join(f"{k}=%s" for k in row)
        vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in row.values()]
        self.q(f"UPDATE {table} SET {sets} WHERE {key}=%s", vals + [id_])


def J(v):
    """JSON scalar for a jsonb column (strings, numbers, lists)."""
    return Jsonb(v)
