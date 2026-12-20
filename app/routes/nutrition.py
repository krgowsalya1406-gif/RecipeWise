from datetime import date, timedelta
from flask import Blueprint, request, g
from .. import db
from ..constants import PLAN_MEALS
from ..utils import ApiError, ok, get_json, login_required, v_str, v_num, v_int, v_date, v_choice, owned_or_404
from ..services.recipe_store import load_recipe

bp = Blueprint("nutrition", __name__, url_prefix="/api/nutrition")


def _goals(uid):
    return db.query("SELECT calorie_target AS calories, protein_target AS protein, carbs_target AS carbs, fat_target AS fat FROM user_preferences WHERE user_id=%s", (uid,), one=True)


def day_summary(uid, day):
    logs = db.query("SELECT * FROM nutrition_logs WHERE user_id=%s AND log_date=%s ORDER BY FIELD(meal_type,'Breakfast','Lunch','Dinner','Snacks'), id", (uid, day))
    tot = {k: round(sum(float(l[k]) for l in logs), 1) for k in ("calories", "protein", "carbs", "fat")}
    goals = _goals(uid)
    pct = {k: round(100 * tot[k] / goals[k]) if goals[k] else 0 for k in tot}
    by_meal = {m: round(sum(float(l["calories"]) for l in logs if l["meal_type"] == m), 1) for m in PLAN_MEALS}
    return {"date": day.isoformat(), "logs": logs, "totals": tot, "goals": goals, "percent": pct, "by_meal": by_meal,
            "macro_calories": {"protein": round(tot["protein"] * 4), "carbs": round(tot["carbs"] * 4), "fat": round(tot["fat"] * 9)}}


@bp.get("/daily")
@login_required
def daily():
    return ok(day_summary(g.uid, v_date(request.args, "date", default=date.today())))


@bp.get("/weekly")
@login_required
def weekly():
    end = v_date(request.args, "end", default=date.today())
    start = end - timedelta(days=6)
    rows = db.query("SELECT log_date, SUM(calories) AS calories, SUM(protein) AS protein, SUM(carbs) AS carbs, SUM(fat) AS fat FROM nutrition_logs "
                    "WHERE user_id=%s AND log_date BETWEEN %s AND %s GROUP BY log_date", (g.uid, start, end))
    by = {r["log_date"]: r for r in rows}
    days = []
    for i in range(7):
        d = start + timedelta(days=i)
        r = by.get(d)
        days.append({"date": d.isoformat(), "label": d.strftime("%a"), **{k: round(float(r[k]), 1) if r else 0 for k in ("calories", "protein", "carbs", "fat")}})
    logged = [d for d in days if d["calories"] > 0]
    avg = {k: round(sum(d[k] for d in logged) / len(logged), 1) if logged else 0 for k in ("calories", "protein", "carbs", "fat")}
    return ok({"days": days, "average": avg, "days_logged": len(logged), "goals": _goals(g.uid)})


def _row(d, uid):
    meal = v_choice(d, "meal_type", PLAN_MEALS, default="Lunch")
    day = v_date(d, "date", default=date.today())
    if d.get("recipe_id"):
        rid = v_int(d, "recipe_id")
        r = load_recipe(rid, uid)
        if not r:
            raise ApiError(404, "Recipe not found.")
        sv = v_num(d, "servings", minimum=0.25, maximum=50, default=1)
        return (uid, rid, r["name"], meal, sv, round(float(r["calories"] or 0) * sv, 1), round(float(r["protein"] or 0) * sv, 1),
                round(float(r["carbs"] or 0) * sv, 1), round(float(r["fat"] or 0) * sv, 1), day)
    name = v_str(d, "food_name", required=True, max_len=160, label="Food name")
    return (uid, None, name, meal, v_num(d, "servings", minimum=0.25, maximum=50, default=1),
            v_num(d, "calories", required=True, minimum=0, maximum=20000, label="Calories"), v_num(d, "protein", minimum=0, maximum=2000, default=0, label="Protein"),
            v_num(d, "carbs", minimum=0, maximum=3000, default=0, label="Carbs"), v_num(d, "fat", minimum=0, maximum=1500, default=0, label="Fat"), day)


@bp.post("/log")
@login_required
def log_food():
    row = _row(get_json(), g.uid)
    db.execute("INSERT INTO nutrition_logs (user_id, recipe_id, food_name, meal_type, servings, calories, protein, carbs, fat, log_date) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", row)
    return ok(day_summary(g.uid, row[-1]), 201)


@bp.delete("/log/<int:lid>")
@login_required
def delete_log(lid):
    row = owned_or_404("nutrition_logs", lid, g.uid)
    db.execute("DELETE FROM nutrition_logs WHERE id=%s AND user_id=%s", (lid, g.uid))
    return ok(day_summary(g.uid, row["log_date"]))
