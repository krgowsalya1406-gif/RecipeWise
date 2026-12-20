import math
from datetime import date
from flask import Blueprint, request, g
from .. import db
from ..constants import DIETS, MEAL_TYPES, DIFFICULTIES, diets_allowed
from ..utils import ApiError, ok, get_json, login_required, v_num, v_int, v_choice, v_list, v_str, v_date, csv_list, owned_or_404
from ..services import calc
from ..services.recipe_store import CARD_COLS, clean_recipe_payload, save_recipe, load_recipe

bp = Blueprint("recipes", __name__, url_prefix="/api")

SORTS = {"newest": "r.id DESC", "time": "r.total_time ASC, r.name ASC", "calories": "n.calories ASC", "protein": "n.protein DESC",
         "cost": "r.cost_per_serving ASC", "name": "r.name ASC"}


def _like(s):
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _qint(name, default, lo, hi):
    try:
        v = int(request.args.get(name, default))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def _cards(rows):
    for r in rows:
        r["is_favourite"] = bool(r.get("is_favourite"))
        r["is_mine"] = r.get("user_id") == g.uid
    return rows


def visible_cards(extra_where="", args=(), order="r.name ASC", limit=None):
    sql = (f"SELECT {CARD_COLS}, (f.id IS NOT NULL) AS is_favourite FROM recipes r LEFT JOIN nutrition_details n ON n.recipe_id=r.id "
           "LEFT JOIN favourites f ON f.recipe_id=r.id AND f.user_id=%s WHERE (r.user_id IS NULL OR r.user_id=%s) " + extra_where +
           f" ORDER BY {order}" + (f" LIMIT {int(limit)}" if limit else ""))
    return _cards(db.query(sql, (g.uid, g.uid) + tuple(args)))


@bp.get("/recipes")
@login_required
def list_recipes():
    where, args = [], []
    q = request.args.get("q", "").strip()[:100]
    if q:
        where.append("(r.name LIKE %s OR r.description LIKE %s OR r.cuisine LIKE %s OR r.region LIKE %s OR EXISTS "
                     "(SELECT 1 FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.recipe_id=r.id AND i.name LIKE %s))")
        args += [_like(q)] * 5
    for col, key in (("r.cuisine", "cuisine"), ("r.meal_type", "meal_type"), ("r.difficulty", "difficulty"), ("r.region", "region")):
        v = request.args.get(key, "").strip()
        if v:
            where.append(f"{col}=%s")
            args.append(v)
    diet = request.args.get("diet", "").strip()
    if diet in DIETS:
        where.append("r.diet_type IN ({})".format(",".join(["%s"] * len(diets_allowed(diet)))))
        args += diets_allowed(diet)
    mt = request.args.get("max_time", "").strip()
    if mt.isdigit():
        where.append("r.total_time<=%s")
        args.append(int(mt))
    for ing in csv_list(request.args.get("ingredient", ""))[:8]:
        where.append("EXISTS (SELECT 1 FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.recipe_id=r.id AND i.name LIKE %s)")
        args.append(_like(ing.lower()))
    scope = request.args.get("scope", "all")
    if scope == "mine":
        where.append("r.user_id=%s")
        args.append(g.uid)
    elif scope == "catalogue":
        where.append("r.user_id IS NULL")
    if request.args.get("favourites") == "1":
        where.append("f.id IS NOT NULL")
    order = SORTS.get(request.args.get("sort", "name"), SORTS["name"])
    page, limit = _qint("page", 1, 1, 10000), _qint("limit", 12, 1, 48)
    w = (" AND " + " AND ".join(where)) if where else ""
    base = ("FROM recipes r LEFT JOIN nutrition_details n ON n.recipe_id=r.id LEFT JOIN favourites f ON f.recipe_id=r.id AND f.user_id=%s "
            "WHERE (r.user_id IS NULL OR r.user_id=%s)" + w)
    total = db.query("SELECT COUNT(*) AS c " + base, [g.uid, g.uid] + args, one=True)["c"]
    rows = db.query(f"SELECT {CARD_COLS}, (f.id IS NOT NULL) AS is_favourite {base} ORDER BY {order} LIMIT %s OFFSET %s",
                    [g.uid, g.uid] + args + [limit, (page - 1) * limit])
    return ok({"items": _cards(rows), "total": total, "page": page, "pages": max(1, math.ceil(total / limit))})


@bp.get("/recipes/meta")
@login_required
def recipe_meta():
    cuisines = [r["cuisine"] for r in db.query("SELECT DISTINCT cuisine FROM recipes WHERE user_id IS NULL OR user_id=%s ORDER BY cuisine", (g.uid,))]
    return ok({"cuisines": cuisines, "meal_types": MEAL_TYPES, "diets": DIETS, "difficulties": DIFFICULTIES})


@bp.get("/recipes/regions")
@login_required
def regions():
    rows = db.query("SELECT region, COUNT(*) AS recipes FROM recipes WHERE region<>'' AND cuisine='Indian' AND (user_id IS NULL OR user_id=%s) "
                    "GROUP BY region ORDER BY recipes DESC, region", (g.uid,))
    return ok(rows)


@bp.post("/recipes/by-ingredients")
@login_required
def by_ingredients():
    """'What's in my fridge?' - rank visible recipes by how many of the user's ingredients they use."""
    d = get_json()
    have = [calc.norm_name(x) for x in v_list(d, "ingredients", max_items=40) if isinstance(x, str) and x.strip()]
    if not have:
        raise ApiError(400, "Add at least one ingredient.")
    diet = v_choice(d, "diet", ["any"] + DIETS, default="any")
    cards = visible_cards("AND r.diet_type IN ({})".format(",".join(["%s"] * len(diets_allowed(diet)))), diets_allowed(diet))
    ids = [c["id"] for c in cards]
    names = {}
    if ids:
        for r in db.query("SELECT ri.recipe_id, i.name FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                          "WHERE ri.recipe_id IN ({})".format(",".join(["%s"] * len(ids))), ids):
            names.setdefault(r["recipe_id"], []).append(r["name"])
    out = []
    for c in cards:
        ing = names.get(c["id"], [])
        if not ing:
            continue
        matched, missing = calc.match_score(have, ing)
        used = [h for h in have if any(calc.names_match(h, n) for n in ing)]
        if not used:
            continue
        c["match_pct"] = round(100 * len(matched) / len(ing))
        c["used"], c["missing"] = used, missing
        out.append(c)
    out.sort(key=lambda c: (-len(c["used"]), -c["match_pct"], len(c["missing"])))
    return ok(out[:24])


@bp.get("/recipes/recommended")
@login_required
def recommended():
    """Taste Profile: rule-based personalised ranking from preferences, favourites and cooking history."""
    prefs = db.query("SELECT * FROM user_preferences WHERE user_id=%s", (g.uid,), one=True)
    cuisines = [c.lower() for c in csv_list(prefs["cuisines"])]
    avoid = csv_list(prefs["allergies"]) + csv_list(prefs["disliked"])
    cards = visible_cards("AND r.diet_type IN ({})".format(",".join(["%s"] * len(diets_allowed(prefs["diet"])))), diets_allowed(prefs["diet"]))
    liked = {}
    for r in db.query("SELECT r.cuisine, COUNT(*) AS c FROM favourites f JOIN recipes r ON r.id=f.recipe_id WHERE f.user_id=%s GROUP BY r.cuisine", (g.uid,)):
        liked[r["cuisine"].lower()] = liked.get(r["cuisine"].lower(), 0) + 2 * r["c"]
    for r in db.query("SELECT r.cuisine, COUNT(*) AS c FROM cooking_history h JOIN recipes r ON r.id=h.recipe_id WHERE h.user_id=%s AND h.action='cooked' GROUP BY r.cuisine", (g.uid,)):
        liked[r["cuisine"].lower()] = liked.get(r["cuisine"].lower(), 0) + r["c"]
    top_liked = max(liked.values()) if liked else 0
    ids = [c["id"] for c in cards]
    ing_rows = {}
    if ids:
        for r in db.query("SELECT ri.recipe_id, i.name, ri.quantity, ri.unit FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                          "WHERE ri.recipe_id IN ({})".format(",".join(["%s"] * len(ids))), ids):
            ing_rows.setdefault(r["recipe_id"], []).append(r)
    scored = []
    for c in cards:
        ings = ing_rows.get(c["id"], [])
        if any(calc.names_match(a, i["name"]) for a in avoid for i in ings):
            continue
        score, reasons = 1.0, []
        if c["cuisine"].lower() in cuisines:
            score += 3
            reasons.append(f"You like {c['cuisine']} food")
        if top_liked and liked.get(c["cuisine"].lower()):
            score += 2 * liked[c["cuisine"].lower()] / top_liked
            reasons.append("Similar to recipes you saved or cooked")
        heat = 0.0
        for i in ings:
            if i["name"] == "red chilli powder":
                heat += float(i["quantity"]) * (1 if i["unit"] == "tsp" else 0.5)
            elif i["name"] == "green chilli":
                heat += 0.5 * float(i["quantity"])
        heat /= max(c["base_servings"], 1)
        if prefs["spice_level"] == "mild":
            score += 1.5 if heat < 0.25 else -1.0
            if heat < 0.25:
                reasons.append("Mild on spice")
        elif prefs["spice_level"] == "hot":
            score += 1.5 if heat >= 0.4 else 0
            if heat >= 0.4:
                reasons.append("Packs some heat")
        cal = float(c["calories"] or 0)
        if 0 < cal <= prefs["calorie_target"] * 0.4:
            score += 0.5
        if c["is_favourite"]:
            score -= 1
        scored.append((score, c, reasons))
    scored.sort(key=lambda x: -x[0])
    top = scored[:12]
    best = top[0][0] if top else 1
    out = []
    for s, c, reasons in top:
        c["match_pct"] = max(40, min(99, round(100 * s / best * 0.99)))
        c["reasons"] = reasons[:3] or ["Popular pick matching your diet"]
        out.append(c)
    return ok(out)


@bp.get("/favourites")
@login_required
def favourites():
    return ok(visible_cards("AND f.id IS NOT NULL", order="f.created_at DESC"))


@bp.post("/recipes/<int:rid>/favourite")
@login_required
def toggle_favourite(rid):
    if not load_recipe(rid, g.uid):
        raise ApiError(404, "Recipe not found.")
    ex = db.query("SELECT id FROM favourites WHERE user_id=%s AND recipe_id=%s", (g.uid, rid), one=True)
    if ex:
        db.execute("DELETE FROM favourites WHERE id=%s", (ex["id"],))
        return ok({"is_favourite": False})
    db.execute("INSERT IGNORE INTO favourites (user_id, recipe_id) VALUES (%s,%s)", (g.uid, rid))
    return ok({"is_favourite": True})


@bp.get("/recipes/recent")
@login_required
def recent():
    rows = db.query(f"SELECT {CARD_COLS}, MAX(h.created_at) AS last_viewed FROM cooking_history h JOIN recipes r ON r.id=h.recipe_id "
                    "LEFT JOIN nutrition_details n ON n.recipe_id=r.id WHERE h.user_id=%s AND h.action='viewed' AND (r.user_id IS NULL OR r.user_id=%s) "
                    "GROUP BY r.id, n.id ORDER BY last_viewed DESC LIMIT 8", (g.uid, g.uid))
    return ok(_cards(rows))


@bp.get("/recipes/<int:rid>")
@login_required
def get_recipe(rid):
    r = load_recipe(rid, g.uid)
    if not r:
        raise ApiError(404, "Recipe not found.")
    last = db.query("SELECT id FROM cooking_history WHERE user_id=%s AND recipe_id=%s AND action='viewed' AND created_at > NOW() - INTERVAL 10 MINUTE",
                    (g.uid, rid), one=True)
    if not last:
        db.execute("INSERT INTO cooking_history (user_id, recipe_id, action) VALUES (%s,%s,'viewed')", (g.uid, rid))
    return ok(r)


@bp.post("/recipes")
@login_required
def create_recipe():
    rid = save_recipe(g.uid, clean_recipe_payload(get_json()))
    return ok(load_recipe(rid, g.uid), 201)


@bp.put("/recipes/<int:rid>")
@login_required
def update_recipe(rid):
    owned_or_404("recipes", rid, g.uid)
    save_recipe(g.uid, clean_recipe_payload(get_json()), rid)
    return ok(load_recipe(rid, g.uid))


@bp.delete("/recipes/<int:rid>")
@login_required
def delete_recipe(rid):
    owned_or_404("recipes", rid, g.uid)
    db.execute("DELETE FROM recipes WHERE id=%s AND user_id=%s", (rid, g.uid))
    return ok({"deleted": rid})


@bp.get("/recipes/<int:rid>/difficulty")
@login_required
def difficulty(rid):
    r = load_recipe(rid, g.uid)
    if not r:
        raise ApiError(404, "Recipe not found.")
    return ok(r["difficulty_analysis"])


@bp.post("/recipes/<int:rid>/cooked")
@login_required
def mark_cooked(rid):
    d = get_json() if request.data else {}
    r = load_recipe(rid, g.uid)
    if not r:
        raise ApiError(404, "Recipe not found.")
    db.execute("INSERT INTO cooking_history (user_id, recipe_id, action) VALUES (%s,%s,'cooked')", (g.uid, rid))
    logged = False
    if d.get("log_nutrition"):
        sv = v_num(d, "servings", minimum=0.25, maximum=20, default=1)
        db.execute("INSERT INTO nutrition_logs (user_id, recipe_id, food_name, meal_type, servings, calories, protein, carbs, fat, log_date) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                   (g.uid, rid, r["name"], v_choice(d, "meal_type", ["Breakfast", "Lunch", "Dinner", "Snacks"], default="Lunch"), sv,
                    round(float(r["calories"] or 0) * sv, 1), round(float(r["protein"] or 0) * sv, 1), round(float(r["carbs"] or 0) * sv, 1),
                    round(float(r["fat"] or 0) * sv, 1), v_date(d, "date", default=date.today())))
        logged = True
    return ok({"cooked": True, "nutrition_logged": logged})
