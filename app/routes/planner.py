import logging
import random
from datetime import date, timedelta
from flask import Blueprint, g, request
from .. import db
from ..constants import PLAN_MEALS, MEAL_SHARE, DIETS
from ..utils import ApiError, ok, get_json, login_required, v_str, v_int, v_num, v_date, v_choice, owned_or_404
from ..services import ai, ai_features, planner as P
from ..services.recipe_store import load_recipe
from ..services.ai import AIError

bp = Blueprint("planner", __name__, url_prefix="/api/planner")
log = logging.getLogger(__name__)


def _monday(d):
    return d - timedelta(days=d.weekday())


@bp.get("")
@login_required
def list_plans():
    return ok(db.query("SELECT p.id, p.name, p.week_start, p.diet, p.calorie_target, p.weekly_budget, p.generated_by, p.created_at, "
                       "(SELECT COUNT(*) FROM meal_plan_items WHERE plan_id=p.id) AS meals FROM meal_plans p WHERE p.user_id=%s "
                       "ORDER BY p.week_start DESC, p.id DESC", (g.uid,)))


@bp.post("/generate")
@login_required
def generate():
    d = get_json()
    prefs = db.query("SELECT * FROM user_preferences WHERE user_id=%s", (g.uid,), one=True)
    diet = v_choice(d, "diet", ["any"] + DIETS, default=prefs["diet"])
    cal = v_int(d, "calorie_target", minimum=800, maximum=6000, default=prefs["calorie_target"], label="Calorie target")
    budget = v_num(d, "weekly_budget", minimum=0, maximum=10000000, default=float(prefs["weekly_budget"]), label="Weekly budget")
    start = v_date(d, "week_start", default=_monday(date.today()))
    name = v_str(d, "name", max_len=120, default=f"Week of {start.strftime('%d %b %Y')}")
    cands = P.candidates_for(g.uid, diet)
    if not cands:
        raise ApiError(400, "No recipes available for those settings.")
    picks, by = None, "rules"
    notice = ai_features.FALLBACK_NOTICE
    if ai.provider():
        try:
            picks = ai_features.ai_plan_picks(cands, cal, budget, diet, prefs["currency"])
            by = "ai"
        except AIError as e:
            log.warning("AI meal plan failed: %s", e)
            notice = ai_features.ERR_NOTICE
    picks = P.rule_based_plan(cands, cal, budget, existing=picks)
    pid = db.execute("INSERT INTO meal_plans (user_id, name, week_start, diet, calorie_target, weekly_budget, generated_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (g.uid, name, start, diet, cal, budget, by))
    rows = []
    for day, row in enumerate(picks):
        for meal in PLAN_MEALS:
            rid, sv = row[meal]
            rows.append((pid, day, meal, rid, sv))
    db.execute_many("INSERT INTO meal_plan_items (plan_id, day_index, meal_type, recipe_id, servings) VALUES (%s,%s,%s,%s,%s)", rows)
    plan = P.plan_detail(pid, g.uid)
    plan["generation"] = {"mode": "ai" if by == "ai" else "fallback", "model": ai.model_name() if by == "ai" else None,
                          "notice": None if by == "ai" else notice}
    return ok(plan, 201)


@bp.get("/<int:pid>")
@login_required
def get_plan(pid):
    return ok(P.plan_detail(pid, g.uid))


@bp.put("/<int:pid>")
@login_required
def update_plan(pid):
    owned_or_404("meal_plans", pid, g.uid)
    d = get_json()
    db.execute("UPDATE meal_plans SET name=%s, week_start=%s, weekly_budget=%s, calorie_target=%s WHERE id=%s AND user_id=%s",
               (v_str(d, "name", required=True, max_len=120, label="Plan name"), v_date(d, "week_start", required=True),
                v_num(d, "weekly_budget", minimum=0, maximum=10000000, default=0), v_int(d, "calorie_target", minimum=800, maximum=6000, default=2000), pid, g.uid))
    return ok(P.plan_detail(pid, g.uid))


@bp.delete("/<int:pid>")
@login_required
def delete_plan(pid):
    owned_or_404("meal_plans", pid, g.uid)
    db.execute("DELETE FROM meal_plans WHERE id=%s AND user_id=%s", (pid, g.uid))
    return ok({"deleted": pid})


def _item_or_404(pid, iid):
    row = db.query("SELECT mi.* FROM meal_plan_items mi JOIN meal_plans p ON p.id=mi.plan_id WHERE mi.id=%s AND mi.plan_id=%s AND p.user_id=%s",
                   (iid, pid, g.uid), one=True)
    if not row:
        raise ApiError(404, "Meal not found.")
    return row


@bp.post("/<int:pid>/items")
@login_required
def add_item(pid):
    owned_or_404("meal_plans", pid, g.uid)
    d = get_json()
    rid = v_int(d, "recipe_id", required=True)
    if not load_recipe(rid, g.uid):
        raise ApiError(404, "Recipe not found.")
    db.execute("INSERT INTO meal_plan_items (plan_id, day_index, meal_type, recipe_id, servings) VALUES (%s,%s,%s,%s,%s)",
               (pid, v_int(d, "day_index", required=True, minimum=0, maximum=6, label="Day"), v_choice(d, "meal_type", PLAN_MEALS, required=True),
                rid, v_num(d, "servings", minimum=0.25, maximum=20, default=1)))
    return ok(P.plan_detail(pid, g.uid), 201)


@bp.put("/<int:pid>/items/<int:iid>")
@login_required
def update_item(pid, iid):
    item = _item_or_404(pid, iid)
    d = get_json()
    rid = item["recipe_id"]
    if d.get("recipe_id"):
        rid = v_int(d, "recipe_id")
        if not load_recipe(rid, g.uid):
            raise ApiError(404, "Recipe not found.")
    db.execute("UPDATE meal_plan_items SET recipe_id=%s, servings=%s WHERE id=%s", (rid, v_num(d, "servings", minimum=0.25, maximum=20, default=float(item["servings"])), iid))
    return ok(P.plan_detail(pid, g.uid))


@bp.delete("/<int:pid>/items/<int:iid>")
@login_required
def delete_item(pid, iid):
    _item_or_404(pid, iid)
    db.execute("DELETE FROM meal_plan_items WHERE id=%s", (iid,))
    return ok(P.plan_detail(pid, g.uid))


@bp.post("/<int:pid>/items/<int:iid>/replace")
@login_required
def replace_item(pid, iid):
    """Swap a meal for another recipe - either the one given or an automatic pick that fits the slot."""
    plan = owned_or_404("meal_plans", pid, g.uid)
    item = _item_or_404(pid, iid)
    d = request.get_json(silent=True) or {}
    if not isinstance(d, dict):
        d = {}
    if d.get("recipe_id"):
        rid = v_int(d, "recipe_id")
        r = load_recipe(rid, g.uid)
        if not r:
            raise ApiError(404, "Recipe not found.")
        target = float(plan["calorie_target"]) * MEAL_SHARE[item["meal_type"]]
        _, sv = P._best_servings({"calories": float(r["calories"] or 1), "cost": float(r["cost_per_serving"] or 0)}, target, 0)
    else:
        cands = [c for c in P.candidates_for(g.uid, plan["diet"]) if c["meal_type"] == item["meal_type"] and c["id"] != item["recipe_id"]]
        if not cands:
            raise ApiError(400, "No other recipes available for this meal.")
        in_plan = {r["recipe_id"] for r in db.query("SELECT recipe_id FROM meal_plan_items WHERE plan_id=%s", (pid,))}
        fresh = [c for c in cands if c["id"] not in in_plan] or cands
        target = float(plan["calorie_target"]) * MEAL_SHARE[item["meal_type"]]
        mb = float(plan["weekly_budget"]) / 7 * MEAL_SHARE[item["meal_type"]]
        scored = sorted(((P._best_servings(c, target, mb)[0] + random.random() * 0.15, c, P._best_servings(c, target, mb)[1]) for c in fresh), key=lambda x: x[0])
        rid, sv = scored[0][1]["id"], scored[0][2]
    db.execute("UPDATE meal_plan_items SET recipe_id=%s, servings=%s WHERE id=%s", (rid, sv, iid))
    return ok(P.plan_detail(pid, g.uid))


@bp.post("/<int:pid>/items/<int:iid>/log")
@login_required
def log_item(pid, iid):
    item = _item_or_404(pid, iid)
    r = load_recipe(item["recipe_id"], g.uid) if item["recipe_id"] else None
    if not r:
        raise ApiError(400, "This meal has no recipe to log.")
    sv = float(item["servings"])
    db.execute("INSERT INTO nutrition_logs (user_id, recipe_id, food_name, meal_type, servings, calories, protein, carbs, fat, log_date) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
               (g.uid, r["id"], r["name"], item["meal_type"], sv, round(float(r["calories"] or 0) * sv, 1), round(float(r["protein"] or 0) * sv, 1),
                round(float(r["carbs"] or 0) * sv, 1), round(float(r["fat"] or 0) * sv, 1), date.today()))
    return ok({"logged": True, "food_name": r["name"]})
