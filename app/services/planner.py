import random
from collections import Counter
from .. import db
from ..constants import PLAN_MEALS, MEAL_SHARE, diets_allowed
from ..utils import ApiError, csv_list
from . import calc


def candidates_for(uid, diet):
    allowed = diets_allowed(diet)
    rows = db.query(
        "SELECT r.id, r.name, r.meal_type, r.cuisine, r.cost_per_serving AS cost, n.calories, n.protein FROM recipes r "
        "JOIN nutrition_details n ON n.recipe_id=r.id WHERE (r.user_id IS NULL OR r.user_id=%s) AND n.calories>0 "
        "AND r.meal_type IN ('Breakfast','Lunch','Dinner','Snacks') AND r.diet_type IN ({})".format(",".join(["%s"] * len(allowed))),
        [uid] + allowed)
    prefs = db.query("SELECT allergies, disliked FROM user_preferences WHERE user_id=%s", (uid,), one=True) or {}
    avoid = csv_list(prefs.get("allergies")) + csv_list(prefs.get("disliked"))
    for r in rows:
        r["calories"], r["cost"] = float(r["calories"]), float(r["cost"] or 0)
    if avoid and rows:
        names = {}
        for x in db.query("SELECT ri.recipe_id, i.name FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                          "WHERE ri.recipe_id IN ({})".format(",".join(["%s"] * len(rows))), [r["id"] for r in rows]):
            names.setdefault(x["recipe_id"], []).append(x["name"])
        rows = [r for r in rows if not any(calc.names_match(a, n) for a in avoid for n in names.get(r["id"], []))]
    return rows


def _best_servings(c, target, meal_budget):
    best = None
    for sv in (0.5, 1, 1.5, 2, 2.5, 3):
        err = abs(c["calories"] * sv - target) / max(target, 1)
        over = max(0.0, c["cost"] * sv - meal_budget) / meal_budget if meal_budget else 0.0
        score = err + over * 1.5 + 0.03 * abs(sv - 1)
        if best is None or score < best[0]:
            best = (score, sv)
    return best


def rule_based_plan(cands, calorie_target, weekly_budget, existing=None):
    """Deterministic-ish planner: picks recipes whose (scaled) calories fit each meal's share of the target, within budget."""
    by_meal = {m: [c for c in cands if c["meal_type"] == m] for m in PLAN_MEALS}
    missing = [m for m, v in by_meal.items() if not v]
    if missing:
        raise ApiError(400, f"Not enough recipes for {', '.join(missing)} with your diet/allergy settings. Add your own recipes or relax the diet.")
    daily_budget = weekly_budget / 7.0 if weekly_budget and weekly_budget > 0 else 0
    used = Counter()
    plan = []
    prev = {}
    for day in range(7):
        row = {}
        for meal in PLAN_MEALS:
            if existing and existing[day].get(meal):
                row[meal] = existing[day][meal]
                used[row[meal][0]] += 1
                continue
            target = calorie_target * MEAL_SHARE[meal]
            mb = daily_budget * MEAL_SHARE[meal]
            scored = []
            for c in by_meal[meal]:
                s, sv = _best_servings(c, target, mb)
                rep = used[c["id"]] * 0.25 + (0.6 if prev.get(meal) == c["id"] else 0)
                scored.append((s + rep + random.random() * 0.12, c, sv))
            scored.sort(key=lambda x: x[0])
            _, c, sv = scored[0]
            row[meal] = (c["id"], sv)
            used[c["id"]] += 1
        prev = {m: row[m][0] for m in row}
        plan.append(row)
    return plan


def plan_detail(pid, uid):
    plan = db.query("SELECT * FROM meal_plans WHERE id=%s AND user_id=%s", (pid, uid), one=True)
    if not plan:
        raise ApiError(404, "Meal plan not found.")
    items = db.query(
        "SELECT mi.id, mi.day_index, mi.meal_type, mi.recipe_id, mi.servings, r.name, r.image_url, r.cost_per_serving, r.total_time, r.cuisine, "
        "n.calories, n.protein, n.carbs, n.fat FROM meal_plan_items mi LEFT JOIN recipes r ON r.id=mi.recipe_id "
        "LEFT JOIN nutrition_details n ON n.recipe_id=r.id WHERE mi.plan_id=%s "
        "ORDER BY mi.day_index, FIELD(mi.meal_type,'Breakfast','Lunch','Dinner','Snacks'), mi.id", (pid,))
    days = [{"day_index": i, "items": [], "calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "cost": 0.0} for i in range(7)]
    for it in items:
        sv = float(it["servings"])
        for k in ("calories", "protein", "carbs", "fat"):
            it[k] = round(float(it[k] or 0) * sv, 1)
        it["cost"] = round(float(it["cost_per_serving"] or 0) * sv, 2)
        it["servings"] = sv
        d = days[it["day_index"]]
        d["items"].append(it)
        for k in ("calories", "protein", "carbs", "fat", "cost"):
            d[k] = round(d[k] + it[k], 1)
    total_cost = round(sum(d["cost"] for d in days), 2)
    budget = float(plan["weekly_budget"] or 0)
    plan["days"] = days
    plan["total_cost"] = total_cost
    plan["avg_calories"] = round(sum(d["calories"] for d in days) / 7)
    plan["within_budget"] = (total_cost <= budget) if budget > 0 else None
    return plan


def aggregate_ingredients(pairs):
    """pairs: [(recipe_id, servings_eaten)] -> merged ingredient needs in each ingredient's pricing unit."""
    need = {}
    for rid, sv in pairs:
        rec = db.query("SELECT base_servings FROM recipes WHERE id=%s", (rid,), one=True)
        if not rec:
            continue
        factor = float(sv) / max(rec["base_servings"], 1)
        rows = db.query("SELECT i.*, ri.quantity AS q, ri.unit AS u FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.recipe_id=%s", (rid,))
        for r in rows:
            if r["name"] in ("water",):
                continue
            cu, val = calc.canonical(r, float(r["q"]) * factor, r["u"])
            e = need.setdefault(r["id"], {"ing": r, "unit": cu, "value": 0.0})
            e["value"] += val
    return need
