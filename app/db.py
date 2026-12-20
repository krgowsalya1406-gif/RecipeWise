"""Thin PyMySQL helper. All queries use parameter binding (%s) - never string formatting of user input."""
import ssl as _ssl
import pymysql
from pymysql.cursors import DictCursor
from flask import g, current_app


def connect(cfg):
    kwargs = dict(host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
                  database=cfg["database"], charset="utf8mb4", cursorclass=DictCursor, autocommit=False)
    if cfg.get("ssl"):
        ctx = _ssl.create_default_context()
        kwargs["ssl"] = ctx
    return pymysql.connect(**kwargs)


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DB"])
    return g.db


def query(sql, args=None, one=False):
    with get_db().cursor() as cur:
        cur.execute(sql, args or ())
        return cur.fetchone() if one else list(cur.fetchall())


def execute(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args or ())
        return cur.lastrowid


def execute_rowcount(sql, args=None):
    with get_db().cursor() as cur:
        return cur.execute(sql, args or ())


def execute_many(sql, rows):
    if not rows:
        return
    with get_db().cursor() as cur:
        cur.executemany(sql, rows)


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
