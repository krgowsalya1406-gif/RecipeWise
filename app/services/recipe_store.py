"""Recipe persistence helpers shared by the recipes, AI and planner routes."""
import json
from .. import db
from ..constants import DIETS, MEAL_TYPES, DIFFICULTIES
from ..utils import ApiError, v_str, v_num, v_int, v_choice, v_list
from . import calc

CARD_COLS = ("r.id, r.user_id, r.name, r.description, r.cuisine, r.region, r.diet_type, r.meal_type, r.prep_time, r.cook_time, "
             "r.total_time, r.difficulty, r.base_servings, r.image_url, r.cost_per_serving, r.is_ai_generated, "
             "n.calories, n.protein, n.carbs, n.fat, n.fiber")
KNOWN_UNITS = set(calc.VOL_ML) | set(calc.WT_G) | {"piece"}


def clean_unit(u):
    u = calc.norm_unit(u)
    return u if u in KNOWN_UNITS else "piece"


def clean_recipe_payload(d):
    name = v_str(d, "name", required=True, max_len=160, label="Recipe name")
    prep = v_int(d, "prep_time", minimum=0, maximum=1440, default=10, label="Prep time")
    cook = v_int(d, "cook_time", minimum=0, maximum=1440, default=20, label="Cook time")
    if prep + cook < 1:
        raise ApiError(400, "Total cooking time must be at least 1 minute.")
    servings = v_int(d, "base_servings", minimum=1, maximum=100, default=2, label="Servings")
    steps_raw = v_list(d, "steps", max_items=60)
    steps = [str(s).strip()[:1000] for s in steps_raw if isinstance(s, (str, int, float)) and str(s).strip()]
    if not steps:
        raise ApiError(400, "Add at least one preparation step.")
    ings = []
    for i, it in enumerate(v_list(d, "ingredients", max_items=60)):
        if not isinstance(it, dict):
            raise ApiError(400, "Each ingredient must be an object.")
        n = v_str(it, "name", required=True, max_len=120, label=f"Ingredient {i + 1} name")
        try:
            q = calc.parse_quantity(it.get("quantity"))
        except (ValueError, TypeError, ZeroDivisionError):
            raise ApiError(400, f"Ingredient '{n}' needs a valid quantity (e.g. 2, 1/2 or 1 1/2).")
        if q <= 0 or q > 100000:
            raise ApiError(400, f"Ingredient '{n}' needs a quantity greater than zero.")
        ings.append({"name": n, "quantity": round(q, 3), "unit": clean_unit(it.get("unit")),
                     "note": v_str(it, "note", max_len=120)})
    if not ings:
        raise ApiError(400, "Add at least one ingredient.")
    img = v_str(d, "image_url", max_len=500)
    if img and not img.lower().startswith(("http://", "https://")):
        raise ApiError(400, "Image URL must start with http:// or https://")
    nut = d.get("nutrition")
    nutrition = None
    if isinstance(nut, dict):
        nutrition = {k: v_num(nut, k, minimum=0, maximum=20000, default=0, label=k) for k in ("calories", "protein", "carbs", "fat", "fiber")}
        if not any(nutrition[k] for k in ("calories", "protein", "carbs", "fat")):
            nutrition = None
    diff = v_choice(d, "difficulty", DIFFICULTIES, default=None)
    return {
        "name": name, "description": v_str(d, "description", max_len=600),
        "cuisine": v_str(d, "cuisine", max_len=40, default="Indian"), "region": v_str(d, "region", max_len=60),
        "diet_type": v_choice(d, "diet_type", DIETS, default="vegetarian"),
        "meal_type": v_choice(d, "meal_type", MEAL_TYPES, default="Lunch"),
        "prep_time": prep, "cook_time": cook, "base_servings": servings, "difficulty": diff,
        "steps": steps, "ingredients": ings, "tips": v_str(d, "tips", max_len=600),
        "serving_suggestions": v_str(d, "serving_suggestions", max_len=400), "image_url": img,
        "nutrition": nutrition, "cost_per_serving": v_num(d, "cost_per_serving", minimum=0, maximum=100000, default=None),
        "is_ai_generated": 1 if d.get("is_ai_generated") else 0,
    }


def save_recipe(uid, p, rid=None):
    """Insert or update a personal recipe from a cleaned payload. Returns recipe id."""
    est_nut, est_cost = calc.estimate_recipe(p["ingredients"], p["base_servings"])
    nutrition = p["nutrition"] or est_nut
    cost = p["cost_per_serving"] if p["cost_per_serving"] is not None else est_cost
    diff = p["difficulty"] or calc.analyze_difficulty(p["steps"], p["prep_time"] + p["cook_time"], len(p["ingredients"]))["level"]
    total = p["prep_time"] + p["cook_time"]
    vals = (p["name"], p["description"], p["cuisine"], p["region"], p["diet_type"], p["meal_type"], p["prep_time"], p["cook_time"], total,
            diff, p["base_servings"], json.dumps(p["steps"]), p["tips"], p["serving_suggestions"], p["image_url"], cost, p["is_ai_generated"])
    if rid is None:
        rid = db.execute(
            "INSERT INTO recipes (user_id, name, description, cuisine, region, diet_type, meal_type, prep_time, cook_time, total_time, difficulty, "
            "base_servings, steps, tips, serving_suggestions, image_url, cost_per_serving, is_ai_generated) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", (uid,) + vals)
    else:
        db.execute(
            "UPDATE recipes SET name=%s, description=%s, cuisine=%s, region=%s, diet_type=%s, meal_type=%s, prep_time=%s, cook_time=%s, "
            "total_time=%s, difficulty=%s, base_servings=%s, steps=%s, tips=%s, serving_suggestions=%s, image_url=%s, cost_per_serving=%s, "
            "is_ai_generated=%s WHERE id=%s AND user_id=%s", vals + (rid, uid))
        db.execute("DELETE FROM recipe_ingredients WHERE recipe_id=%s", (rid,))
    for i, it in enumerate(p["ingredients"]):
        ing = calc.get_or_create_ingredient(it["name"])
        db.execute("INSERT INTO recipe_ingredients (recipe_id, ingredient_id, quantity, unit, note, sort_order) VALUES (%s,%s,%s,%s,%s,%s)",
                   (rid, ing["id"], it["quantity"], it["unit"], it.get("note", ""), i))
    db.execute("INSERT INTO nutrition_details (recipe_id, calories, protein, carbs, fat, fiber) VALUES (%s,%s,%s,%s,%s,%s) "
               "ON DUPLICATE KEY UPDATE calories=VALUES(calories), protein=VALUES(protein), carbs=VALUES(carbs), fat=VALUES(fat), fiber=VALUES(fiber)",
               (rid, nutrition["calories"], nutrition["protein"], nutrition["carbs"], nutrition["fat"], nutrition.get("fiber", 0) or 0))
    return rid


def _steps(v):
    if isinstance(v, (bytes, bytearray)):
        v = v.decode()
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = [v]
    return v or []


def recipe_ingredients(rid):
    return db.query(
        "SELECT ri.id, i.id AS ingredient_id, i.name, i.category, ri.quantity, ri.unit, ri.note FROM recipe_ingredients ri "
        "JOIN ingredients i ON i.id = ri.ingredient_id WHERE ri.recipe_id=%s ORDER BY ri.sort_order, ri.id", (rid,))


def load_recipe(rid, uid):
    """Full recipe (with ingredients/steps) if visible to the user, else None."""
    row = db.query(
        f"SELECT {CARD_COLS}, r.steps, r.tips, r.serving_suggestions, (f.id IS NOT NULL) AS is_favourite "
        "FROM recipes r LEFT JOIN nutrition_details n ON n.recipe_id=r.id "
        "LEFT JOIN favourites f ON f.recipe_id=r.id AND f.user_id=%s "
        "WHERE r.id=%s AND (r.user_id IS NULL OR r.user_id=%s)", (uid, rid, uid), one=True)
    if not row:
        return None
    row["steps"] = _steps(row["steps"])
    row["is_favourite"] = bool(row["is_favourite"])
    row["is_mine"] = row["user_id"] == uid
    row["ingredients"] = recipe_ingredients(rid)
    row["difficulty_analysis"] = calc.analyze_difficulty(row["steps"], row["total_time"], len(row["ingredients"]))
    return row
