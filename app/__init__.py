import logging
import os
from flask import Flask, jsonify, request, session, send_from_directory, render_template, redirect, make_response
import pymysql
from .config import Config, validate_config
from . import db
from .utils import ApiError, json_default

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(overrides=None):
    validate_config()
    app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), template_folder=os.path.join(ROOT, "templates"))
    app.config.from_object(Config)
    app.config["DB"] = dict(Config.DB)
    if overrides:
        app.config.update(overrides)
    app.json.default = json_default
    app.json.sort_keys = False
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.teardown_appcontext(db.close_db)

    from .routes import auth, profile, recipes, portion, pantry, planner, nutrition, grocery, ai, dashboard, v2, community, extras
    for m in (auth, profile, recipes, portion, pantry, planner, nutrition, grocery, ai, dashboard, v2, community, extras):
        app.register_blueprint(m.bp)

    if app.config["AUTO_INIT_DB"]:
        with app.app_context():
            from . import seed
            seed.init_schema()
            try:   # 2.0 tables are additive; a problem here must never stop the original app from starting
                seed.init_schema(v2=True)
            except Exception:
                db.rollback()
                app.logger.exception("2.0 schema update failed - original features still work")
            res = seed.seed_catalogue()
            app.logger.info("Database ready (seed: %s)", res)

    @app.before_request
    def csrf_guard():
        # JSON API only accepts state-changing calls that carry our custom header (cannot be sent cross-site by plain forms).
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/"):
            if request.headers.get("X-Requested-With") != "RecipeWise":
                return jsonify(ok=False, error="Missing X-Requested-With header."), 403

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(ApiError)
    def api_error(e):
        db.rollback()
        return jsonify(ok=False, error=e.message, **e.extra), e.status

    def integrity(e):
        db.rollback()
        app.logger.warning("Integrity error: %s", e)
        return jsonify(ok=False, error="That conflicts with existing data (duplicate or in use)."), 409
    app.register_error_handler(pymysql.err.IntegrityError, integrity)
    try:
        import psycopg2
        app.register_error_handler(psycopg2.IntegrityError, integrity)
    except ImportError:
        pass

    @app.errorhandler(404)
    def nf(e):
        if request.path.startswith("/api/"):
            return jsonify(ok=False, error="Endpoint not found."), 404
        return make_response(render_template("404.html"), 404)

    @app.errorhandler(405)
    def na(e):
        return jsonify(ok=False, error="Method not allowed."), 405

    @app.errorhandler(413)
    def too_big(e):
        return jsonify(ok=False, error="Request too large."), 413

    @app.errorhandler(Exception)
    def unhandled(e):
        db.rollback()
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify(ok=False, error=e.description), e.code
        app.logger.exception("Unhandled error")
        return jsonify(ok=False, error="Something went wrong on our side. Please try again."), 500

    # ---- pages -----------------------------------------------------------
    @app.get("/")
    def landing():
        return render_template("landing.html")

    @app.get("/login")
    @app.get("/register")
    @app.get("/forgot-password")
    @app.get("/reset-password")
    def auth_page():
        if session.get("uid") and request.path in ("/login", "/register"):
            return redirect("/app")
        return render_template("auth.html")

    @app.get("/app")
    def spa():
        if not session.get("uid"):
            return redirect("/login?next=/app")
        resp = make_response(render_template("app.html"))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/healthz")
    def health():
        try:
            db.query("SELECT 1")
            return jsonify(status="ok", database="up")
        except Exception as e:
            cfg = app.config["DB"]
            db.rollback()
            # Safe diagnostics only: no host, user or password.
            hint = ("No database URL is set (DATABASE_URL / POSTGRES_URL) - the app is trying localhost."
                    if cfg["host"] in ("localhost", "127.0.0.1") and app.config.get("IS_PROD") else "")
            return jsonify(status="degraded", database="down", engine=cfg.get("engine"),
                           error=type(e).__name__, hint=hint), 503

    return app
