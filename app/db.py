"""Thin DB helper supporting MySQL/MariaDB (PyMySQL) and PostgreSQL (psycopg2).

All queries use parameter binding (%s) - never string formatting of user input.
Application SQL is written in MySQL dialect; for PostgreSQL it is translated by `_pg()` below.
"""
import os
import re
import ssl as _ssl
from flask import g, current_app

_SCHEMA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "database")
# Conflict targets used by "ON DUPLICATE KEY UPDATE" statements (PostgreSQL needs them explicitly).
_CONFLICT = {"ingredients": "name", "nutrition_details": "recipe_id"}
_NO_ID = {"user_profiles", "user_preferences", "favourites", "nutrition_details"}


def is_pg(cfg=None):
    return (cfg or current_app.config["DB"]).get("engine") == "postgres"


def connect(cfg):
    if cfg.get("engine") == "postgres":
        import psycopg2
        import psycopg2.extras
        import psycopg2.extensions as ext
        ext.register_adapter(bool, lambda b: ext.AsIs(int(b)))
        schema = os.getenv("DB_SCHEMA", "").strip()   # optional: keep our tables in their own schema of a shared database
        if schema:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise RuntimeError("DB_SCHEMA must be a simple identifier")
            _ensure_schema(cfg, schema)
        conn = psycopg2.connect(host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
                                dbname=cfg["database"], sslmode="require" if cfg.get("ssl") else "prefer",
                                options=f"-c search_path={schema},public" if schema else None,
                                cursor_factory=psycopg2.extras.RealDictCursor)
        conn.autocommit = False
        return conn
    import pymysql
    from pymysql.cursors import DictCursor
    kwargs = dict(host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
                  database=cfg["database"], charset="utf8mb4", cursorclass=DictCursor, autocommit=False)
    if cfg.get("ssl"):
        kwargs["ssl"] = _ssl.create_default_context()
    return pymysql.connect(**kwargs)


_schemas_ready = set()


def _ensure_schema(cfg, schema):
    key = (cfg["host"], cfg["database"], schema)
    if key in _schemas_ready:
        return
    import psycopg2
    c = psycopg2.connect(host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
                         dbname=cfg["database"], sslmode="require" if cfg.get("ssl") else "prefer")
    c.autocommit = True
    with c.cursor() as cur:
        cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    c.close()
    _schemas_ready.add(key)


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DB"])
    return g.db


def _pg(sql, want_id=False):
    """Translate the app's MySQL-dialect SQL to PostgreSQL."""
    s = sql.replace("CURDATE()", "CURRENT_DATE")
    s = re.sub(r"INTERVAL\s+(\d+)\s+(MINUTE|HOUR|DAY)S?\b", lambda m: f"INTERVAL '{m.group(1)} {m.group(2).lower()}s'", s)
    s = re.sub(r"\bLIKE\b", "ILIKE", s)
    s = re.sub(r"\bFIELD\((\w+(?:\.\w+)?),\s*([^)]*)\)", r"array_position(ARRAY[\2]::text[], \1::text)", s)
    m = re.match(r"\s*INSERT\s+(IGNORE\s+)?INTO\s+(\w+)", s, re.I)
    tbl = m.group(2) if m else None
    if m and m.group(1):
        s = re.sub(r"INSERT\s+IGNORE", "INSERT", s, count=1, flags=re.I).rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    dup = re.search(r"\s+ON DUPLICATE KEY UPDATE\s+(.*)$", s, re.S | re.I)
    if dup:
        assigns = dup.group(1)
        head = s[:dup.start()]
        if re.fullmatch(r"\s*(\w+)=\1\s*", assigns):          # no-op update
            s = f"{head} ON CONFLICT ({_CONFLICT[tbl]}) DO NOTHING"
        else:
            assigns = re.sub(r"VALUES\((\w+)\)", r"EXCLUDED.\1", assigns)
            s = f"{head} ON CONFLICT ({_CONFLICT[tbl]}) DO UPDATE SET {assigns}"
    if want_id and m and tbl not in _NO_ID and "RETURNING" not in s.upper():
        s = s.rstrip().rstrip(";") + " RETURNING id"
    return s


def query(sql, args=None, one=False):
    pg = is_pg()
    with get_db().cursor() as cur:
        cur.execute(_pg(sql) if pg else sql, args or ())
        return cur.fetchone() if one else list(cur.fetchall())


def execute(sql, args=None):
    pg = is_pg()
    with get_db().cursor() as cur:
        if not pg:
            cur.execute(sql, args or ())
            return cur.lastrowid
        q = _pg(sql, want_id=True)
        cur.execute(q, args or ())
        if q.rstrip().upper().endswith("RETURNING ID"):
            row = cur.fetchone()
            return row["id"] if row else 0
        return 0


def execute_rowcount(sql, args=None):
    pg = is_pg()
    with get_db().cursor() as cur:
        r = cur.execute(_pg(sql) if pg else sql, args or ())
        return cur.rowcount if pg else r


def execute_many(sql, rows):
    if not rows:
        return
    pg = is_pg()
    with get_db().cursor() as cur:
        cur.executemany(_pg(sql) if pg else sql, rows)


def rollback():
    db = g.get("db")
    if db is not None:
        db.rollback()


def close_db(exc=None):
    db = g.pop("db", None)
    if db is None:
        return
    try:
        if exc is None:
            db.commit()
        else:
            db.rollback()
    finally:
        db.close()


def schema_path(cfg=None, v2=False):
    base = "schema_v2" if v2 else "schema"
    return os.path.join(_SCHEMA_DIR, base + ("_pg.sql" if is_pg(cfg) else ".sql"))
