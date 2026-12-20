from datetime import date
from flask import Blueprint, g
from .. import db
from ..utils import ok, login_required
from .nutrition import day_summary
from .pantry import pantry_alerts
from .recipes import visible_cards

bp = Blueprint("dashboard", __name__, url_prefix="/api")


@bp.get("/dashboard")
@login_required
def dashboard():
    uid = g.uid
    user = db.query("SELECT name FROM users WHERE id=%s", (uid,), one=True)
    count = lambda sql: db.query(sql, (uid,), one=True)["c"]
    stats = {
        "recipes": db.query("SELECT COUNT(*) AS c FROM recipes WHERE user_id IS NULL OR user_id=%s", (uid,), one=True)["c"],
        "my_recipes": count("SELECT COUNT(*) AS c FROM recipes WHERE user_id=%s"),
        "favourites": count("SELECT COUNT(*) AS c FROM favourites WHERE user_id=%s"),
        "meal_plans": count("SELECT COUNT(*) AS c FROM meal_plans WHERE user_id=%s"),
        "pantry": count("SELECT COUNT(*) AS c FROM pantry_items WHERE user_id=%s"),
        "shopping_lists": count("SELECT COUNT(*) AS c FROM shopping_lists WHERE user_id=%s"),
    }
    alerts = pantry_alerts(uid)
    latest_plan = db.query("SELECT id, name, week_start FROM meal_plans WHERE user_id=%s ORDER BY week_start DESC, id DESC LIMIT 1", (uid,), one=True)
    today_meals = []
    if latest_plan:
        idx = (date.today() - latest_plan["week_start"]).days
        if 0 <= idx <= 6:
            today_meals = db.query("SELECT mi.id, mi.meal_type, mi.servings, r.id AS recipe_id, r.name, r.image_url FROM meal_plan_items mi LEFT JOIN recipes r ON r.id=mi.recipe_id "
                                   "WHERE mi.plan_id=%s AND mi.day_index=%s ORDER BY FIELD(mi.meal_type,'Breakfast','Lunch','Dinner','Snacks')", (latest_plan["id"], idx))
    recent = visible_cards("AND r.id IN (SELECT recipe_id FROM (SELECT recipe_id FROM cooking_history WHERE user_id=%s AND action='viewed' "
                           "GROUP BY recipe_id ORDER BY MAX(created_at) DESC LIMIT 6) t)", (uid,), order="r.id DESC")
    return ok({"name": user["name"], "stats": stats,
               "alerts": {"expired": alerts["expired"][:5], "expiring": alerts["expiring"][:5], "low": alerts["low"][:5],
                          "count": len(alerts["expired"]) + len(alerts["expiring"]) + len(alerts["low"])},
               "nutrition": day_summary(uid, date.today()), "latest_plan": latest_plan, "today_meals": today_meals, "recent": recent})


@bp.get("/public/featured")
def featured():
    """Public landing-page data: a handful of catalogue recipes (no login needed)."""
    rows = db.query("SELECT r.id, r.name, r.description, r.cuisine, r.meal_type, r.diet_type, r.total_time, r.difficulty, r.image_url, n.calories "
                    "FROM recipes r LEFT JOIN nutrition_details n ON n.recipe_id=r.id WHERE r.user_id IS NULL AND r.image_url<>'' "
                    "ORDER BY MOD(r.id * 7, 11), r.id LIMIT 6")
    total = db.query("SELECT COUNT(*) AS c FROM recipes WHERE user_id IS NULL", one=True)["c"]
    return ok({"recipes": rows, "catalogue_size": total})
