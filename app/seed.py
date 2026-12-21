"""Schema creation and catalogue seeding. Idempotent."""
import json
import os
from . import db
from .seed_data import INGREDIENTS, RECIPES, IMAGES
from .services import calc

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "database", "schema.sql")


def init_schema(v2=False):
    with open(db.schema_path(v2=v2), encoding="utf-8") as f:
        sql = f.read()
    statements = []
    for chunk in sql.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt:
            statements.append(stmt)
    for stmt in statements:
        db.execute(stmt)
    db.get_db().commit()
    return len(statements)


def seed_catalogue(force=False):
    """Insert ingredients and built-in recipes. Skips if built-in recipes already exist (unless force)."""
    existing = db.query("SELECT COUNT(*) AS c FROM recipes WHERE user_id IS NULL", one=True)["c"]
    if existing and not force:
        return {"ingredients": 0, "recipes": 0, "skipped": True}
    n_ing = 0
    for (name, cat, kcal, pro, carb, fat, price, punit, gpp, dens) in INGREDIENTS:
        n_ing += db.execute_rowcount(
            "INSERT INTO ingredients (name, category, kcal, protein, carbs, fat, price, price_unit, grams_per_piece, density) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE category=VALUES(category), kcal=VALUES(kcal), "
            "protein=VALUES(protein), carbs=VALUES(carbs), fat=VALUES(fat), price=VALUES(price), price_unit=VALUES(price_unit), "
            "grams_per_piece=VALUES(grams_per_piece), density=VALUES(density)",
            (name, cat, kcal, pro, carb, fat, price, punit, gpp, dens)) and 1
    db.get_db().commit()
    n_rec = 0
    for (name, cuisine, region, diet, meal, prep, cook, servings, img, desc, ings, steps, tip) in RECIPES:
        if db.query("SELECT id FROM recipes WHERE user_id IS NULL AND name=%s", (name,), one=True):
            continue
        items = [{"name": n, "quantity": q, "unit": u} for n, q, u in ings]
        nutr, cost = calc.estimate_recipe(items, servings)
        diff = calc.analyze_difficulty(steps, prep + cook, len(ings))["level"]
        rid = db.execute(
            "INSERT INTO recipes (user_id, name, description, cuisine, region, diet_type, meal_type, prep_time, cook_time, total_time, "
            "difficulty, base_servings, steps, tips, image_url, cost_per_serving) VALUES (NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (name, desc, cuisine, region, diet, meal, prep, cook, prep + cook, diff, servings, json.dumps(steps), tip, IMAGES.get(img, ""), cost))
        for i, it in enumerate(items):
            ing = calc.find_ingredient(it["name"])
            db.execute("INSERT INTO recipe_ingredients (recipe_id, ingredient_id, quantity, unit, sort_order) VALUES (%s,%s,%s,%s,%s)",
                       (rid, ing["id"], it["quantity"], it["unit"], i))
        db.execute("INSERT INTO nutrition_details (recipe_id, calories, protein, carbs, fat, fiber) VALUES (%s,%s,%s,%s,%s,0)",
                   (rid, nutr["calories"], nutr["protein"], nutr["carbs"], nutr["fat"]))
        n_rec += 1
    db.get_db().commit()
    return {"ingredients": len(INGREDIENTS), "recipes": n_rec, "skipped": False}
