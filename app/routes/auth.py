import hashlib
import logging
import secrets
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from flask import Blueprint, session, request, current_app, g
from werkzeug.security import generate_password_hash, check_password_hash
from .. import db
from ..utils import (ApiError, ok, get_json, v_str, check_email, check_password, login_required)
from ..services import ai

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
log = logging.getLogger(__name__)
_attempts = {}  # naive in-memory throttle (per worker). Use Redis/WAF for multi-instance production.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _throttled(key, limit=8, window=600):
    now = time.time()
    hits = [t for t in _attempts.get(key, []) if now - t < window]
    _attempts[key] = hits
    return len(hits) >= limit


def _fail(key):
    _attempts.setdefault(key, []).append(time.time())


def user_payload(uid):
    u = db.query("SELECT id, email, name, created_at FROM users WHERE id=%s", (uid,), one=True)
    if not u:
        return None
    u["profile"] = db.query("SELECT bio, phone, region, household_size, avatar_emoji FROM user_profiles WHERE user_id=%s", (uid,), one=True)
    u["preferences"] = db.query("SELECT diet, cuisines, allergies, disliked, spice_level, calorie_target, protein_target, carbs_target, fat_target, "
                                "weekly_budget, currency, unit_system FROM user_preferences WHERE user_id=%s", (uid,), one=True)
    return u


def _login(uid):
    session.clear()
    session["uid"] = uid
    session.permanent = True


@bp.post("/register")
def register():
    d = get_json()
    name = v_str(d, "name", required=True, min_len=2, max_len=100, label="Name")
    email = v_str(d, "email", required=True, max_len=190, label="Email").lower()
    check_email(email)
    check_password(d.get("password"))
    if db.query("SELECT id FROM users WHERE email=%s", (email,), one=True):
        raise ApiError(409, "An account with this email already exists.")
    uid = db.execute("INSERT INTO users (email, password_hash, name) VALUES (%s,%s,%s)", (email, generate_password_hash(d["password"]), name))
    db.execute("INSERT INTO user_profiles (user_id) VALUES (%s)", (uid,))
    db.execute("INSERT INTO user_preferences (user_id) VALUES (%s)", (uid,))
    db.get_db().commit()
    _login(uid)
    return ok(user_payload(uid), 201)


@bp.post("/login")
def login():
    d = get_json()
    email = v_str(d, "email", required=True, max_len=190, label="Email").lower()
    pw = d.get("password")
    key = f"{request.remote_addr}|{email}"
    if _throttled(key):
        raise ApiError(429, "Too many failed attempts. Please wait a few minutes and try again.")
    u = db.query("SELECT id, password_hash FROM users WHERE email=%s", (email,), one=True)
    good = check_password_hash(u["password_hash"] if u else _DUMMY_HASH, pw if isinstance(pw, str) else "")
    if not u or not good:
        _fail(key)
        raise ApiError(401, "Invalid email or password.")
    _attempts.pop(key, None)
    db.execute("UPDATE users SET last_login=NOW() WHERE id=%s", (u["id"],))
    _login(u["id"])
    return ok(user_payload(u["id"]))


@bp.post("/logout")
def logout():
    session.clear()
    return ok({"message": "Logged out."})


@bp.get("/me")
def me():
    uid = session.get("uid")
    if not uid:
        return ok(None, authenticated=False)
    u = user_payload(uid)
    if not u:
        session.clear()
        return ok(None, authenticated=False)
    return ok(u, authenticated=True, ai=ai.status())


def _send_mail(to, subject, body):
    c = current_app.config
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["MAIL_FROM"], to, subject
    msg.set_content(body)
    with smtplib.SMTP(c["SMTP_HOST"], c["SMTP_PORT"], timeout=15) as s:
        s.starttls()
        if c["SMTP_USER"]:
            s.login(c["SMTP_USER"], c["SMTP_PASSWORD"])
        s.send_message(msg)


@bp.post("/forgot-password")
def forgot_password():
    d = get_json()
    email = v_str(d, "email", required=True, max_len=190, label="Email").lower()
    check_email(email)
    key = f"fp|{request.remote_addr}"
    if _throttled(key, limit=10, window=900):
        raise ApiError(429, "Too many requests. Please try again later.")
    _fail(key)
    generic = "If an account exists for that email, a password reset link has been sent."
    u = db.query("SELECT id FROM users WHERE email=%s", (email,), one=True)
    extra = {}
    if u:
        token = secrets.token_urlsafe(32)
        db.execute("UPDATE password_resets SET used=1 WHERE user_id=%s AND used=0", (u["id"],))
        db.execute("INSERT INTO password_resets (user_id, token_hash, expires_at) VALUES (%s,%s,%s)",
                   (u["id"], hashlib.sha256(token.encode()).hexdigest(), datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)))
        base = current_app.config["PUBLIC_URL"] or request.host_url.rstrip("/")
        link = f"{base}/reset-password?token={token}"
        if current_app.config["SMTP_HOST"]:
            try:
                db.get_db().commit()
                _send_mail(email, "Reset your RecipeWise AI password",
                           f"Hi,\n\nUse this link within 1 hour to reset your password:\n{link}\n\nIf you did not request this, ignore this email.")
            except Exception as e:  # noqa
                log.error("Failed to send reset email: %s", e)
        elif current_app.config["SHOW_RESET_LINK"]:
            extra = {"reset_link": link, "demo_notice": "Demo mode: email sending is not configured, so the reset link is shown here. Disable SHOW_RESET_LINK in production."}
        else:
            log.warning("Password reset requested but SMTP is not configured; link: %s", link)
    return ok({"message": generic}, **extra)


@bp.post("/reset-password")
def reset_password():
    d = get_json()
    token = v_str(d, "token", required=True, max_len=200, label="Reset token")
    check_password(d.get("password"))
    h = hashlib.sha256(token.encode()).hexdigest()
    row = db.query("SELECT id, user_id FROM password_resets WHERE token_hash=%s AND used=0 AND expires_at > %s", (h, datetime.now(timezone.utc).replace(tzinfo=None)), one=True)
    if not row:
        raise ApiError(400, "This reset link is invalid or has expired. Please request a new one.")
    db.execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(d["password"]), row["user_id"]))
    db.execute("UPDATE password_resets SET used=1 WHERE user_id=%s", (row["user_id"],))
    session.clear()
    return ok({"message": "Password updated. You can now log in."})
