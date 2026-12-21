"""Configuration, driven entirely by environment variables (see .env.example)."""
import os
import secrets
from urllib.parse import urlparse, parse_qs, unquote

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv is optional at runtime
    pass


def env_bool(name, default=False):
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _db_config():
    url = ""
    for name in ("DATABASE_URL", "POSTGRES_URL_NON_POOLING", "POSTGRES_URL", "MYSQL_URL"):   # Vercel/Neon/Railway variable names
        url = os.getenv(name, "").strip()
        if url:
            break
    cfg = dict(engine="mysql", host="localhost", port=3306, user="root", password="", database="recipewise_ai", ssl=False)
    if url:
        u = urlparse(url)
        pg = u.scheme.startswith("postgres")
        cfg.update(engine="postgres" if pg else "mysql")
        cfg.update(host=u.hostname or "localhost", port=u.port or (5432 if pg else 3306),
                   user=unquote(u.username or ""), password=unquote(u.password or ""),
                   database=(u.path or "/recipewise_ai").lstrip("/"))
        q = parse_qs(u.query)
        if q.get("ssl", ["false"])[0].lower() in ("1", "true", "required") or q.get("sslmode", [""])[0] in ("require", "verify-ca", "verify-full"):
            cfg["ssl"] = True
    else:
        cfg.update(host=os.getenv("DB_HOST", cfg["host"]), port=int(os.getenv("DB_PORT", cfg["port"])),
                   user=os.getenv("DB_USER", cfg["user"]), password=os.getenv("DB_PASSWORD", cfg["password"]),
                   database=os.getenv("DB_NAME", cfg["database"]))
    if env_bool("DB_SSL"):
        cfg["ssl"] = True
    return cfg


class Config:
    APP_ENV = os.getenv("APP_ENV", "development")
    IS_PROD = APP_ENV == "production"
    SECRET_KEY = os.getenv("SECRET_KEY") or ("dev-only-secret-change-me" if not IS_PROD else None)
    DB = _db_config()
    AUTO_INIT_DB = env_bool("AUTO_INIT_DB", False)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PROD
    SESSION_COOKIE_NAME = "recipewise_session"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 14
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024   # photo scans arrive as (client-resized) base64 JSON

    # AI (all optional; without a key the app runs in labelled fallback mode)
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    AI_PROVIDER = os.getenv("AI_PROVIDER", "").lower()  # anthropic | openai | "" (auto)
    AI_MODEL = os.getenv("AI_MODEL", "")
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))

    # Password-reset delivery
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "RecipeWise AI <no-reply@recipewise.local>")
    # Demo convenience: return the reset link in the API response when no SMTP is configured.
    SHOW_RESET_LINK = env_bool("SHOW_RESET_LINK", not IS_PROD)
    PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")


def validate_config():
    if not Config.SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
