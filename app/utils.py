import re
import functools
from datetime import date, datetime
from decimal import Decimal
from flask import request, session, jsonify, g
from . import db


class ApiError(Exception):
    def __init__(self, status, message, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


def ok(data=None, status=200, **extra):
    body = {"ok": True}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), status


def json_default(o):
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    raise TypeError(f"Cannot serialise {type(o)}")


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        uid = session.get("uid")
        if not uid:
            raise ApiError(401, "Please log in to continue.")
        g.uid = uid
        return fn(*a, **kw)
    return wrapper


def get_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "A JSON object body is required.")
    return data


# ---- validators ----------------------------------------------------------
def v_str(d, key, *, required=False, max_len=255, min_len=0, default="", label=None):
    label = label or key
    v = d.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise ApiError(400, f"{label} is required.")
        return default
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise ApiError(400, f"{label} must be text.")
    v = str(v).strip()
    if len(v) < min_len:
        raise ApiError(400, f"{label} must be at least {min_len} characters.")
    if len(v) > max_len:
        raise ApiError(400, f"{label} must be at most {max_len} characters.")
    return v


def v_num(d, key, *, required=False, minimum=None, maximum=None, default=None, label=None):
    label = label or key
    v = d.get(key)
    if v is None or v == "":
        if required:
            raise ApiError(400, f"{label} is required.")
        return default
    try:
        if isinstance(v, bool):
            raise ValueError
        v = float(v)
    except (TypeError, ValueError):
        raise ApiError(400, f"{label} must be a number.")
    if v != v or v in (float("inf"), float("-inf")):
        raise ApiError(400, f"{label} must be a valid number.")
    if minimum is not None and v < minimum:
        raise ApiError(400, f"{label} must be at least {minimum}.")
    if maximum is not None and v > maximum:
        raise ApiError(400, f"{label} must be at most {maximum}.")
    return v


def v_int(d, key, **kw):
    v = v_num(d, key, **kw)
    return None if v is None else int(round(v))


def v_choice(d, key, choices, *, default=None, required=False, label=None):
    v = d.get(key)
    if v is None or v == "":
        if required:
            raise ApiError(400, f"{label or key} is required.")
        return default
    if v not in choices:
        raise ApiError(400, f"{label or key} must be one of: {', '.join(choices)}.")
    return v


def v_date(d, key, *, required=False, default=None):
    v = d.get(key)
    if not v:
        if required:
            raise ApiError(400, f"{key} is required.")
        return default
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(400, f"{key} must be a date in YYYY-MM-DD format.")


def v_list(d, key, *, max_items=100):
    v = d.get(key)
    if v is None:
        return []
    if not isinstance(v, list):
        raise ApiError(400, f"{key} must be a list.")
    if len(v) > max_items:
        raise ApiError(400, f"{key} has too many items (max {max_items}).")
    return v


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def check_email(email):
    if not EMAIL_RE.match(email) or len(email) > 190:
        raise ApiError(400, "Please enter a valid email address.")


def check_password(pw):
    if not isinstance(pw, str) or len(pw) < 8 or len(pw) > 128:
        raise ApiError(400, "Password must be 8-128 characters long.")
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ApiError(400, "Password must contain at least one letter and one number.")


def owned_or_404(table, row_id, uid, col="user_id"):
    # table is always a hard-coded literal at call sites, never user input
    row = db.query(f"SELECT * FROM {table} WHERE id=%s AND {col}=%s", (row_id, uid), one=True)
    if not row:
        raise ApiError(404, "Not found.")
    return row


def csv_list(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]
