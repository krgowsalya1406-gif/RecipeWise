"""Cooking Ideas: emergency (few-ingredient) cooking, mood cooking, festival planner and a cost saver.
Mood and festival suggestions are simple labelled rules over the recipe catalogue, not AI. Every query is scoped to g.uid."""
from flask import Blueprint, g, request
from .. import db
from ..utils import ApiError, ok, login_required
from ..services import calc
from ..services.ai_features import find_substitutes
from .recipes import visible_cards

bp = Blueprint("extras", __name__, url_prefix="/api/extras")

# mood -> (label, why, max total minutes or None, keywords matched on name/description/ingredients)
MOODS = {
    "tired": ("Tired", "Quick, low-effort dishes so you spend less time at the stove.", 25, ["khichdi", "upma", "omelette", "toast", "sandwich", "pasta", "noodles", "rice", "egg", "poha"]),
    "stressed": ("Stressed", "Warm comfort food that is simple and forgiving.", 40, ["soup", "rasam", "khichdi", "curd rice", "dal", "porridge", "pongal", "tea", "milk"]),
    "sad": ("Feeling low", "Comforting treats and familiar favourites.", 45, ["chocolate", "payasam", "kheer", "halwa", "cake", "pudding", "biryani", "pasta", "ice cream"]),
    "happy": ("Celebrating", "Something a little special to share.", None, ["biryani", "cake", "kheer", "payasam", "halwa", "pulao", "paneer", "gulab", "laddu"]),
    "energetic": ("Energetic", "Dishes worth the effort when you feel like cooking.", None, ["biryani", "dosa", "curry", "kofta", "pulao", "roast", "masala"]),
    "sick": ("Under the weather", "Light, easy-to-digest food. This is general comfort food, not medical advice.", 30, ["soup", "rasam", "khichdi", "porridge", "kanji", "congee", "broth", "idli", "curd rice", "dalia"]),
    "healthy": ("Eating healthy", "Lighter, high-protein or vegetable-heavy dishes.", 40, ["salad", "sprout", "dal", "oats", "quinoa", "vegetable", "chana", "moong", "grilled", "soup"]),
}

# festival -> (label, note, keywords). Dates are not computed here; pick the festival you are cooking for.
FESTIVALS = {
    "pongal": ("Pongal", "Harvest festival of Tamil Nadu: rice, jaggery and lentil dishes.", ["pongal", "payasam", "sakkarai", "vadai", "vada", "sambar", "rice"]),
    "diwali": ("Diwali", "Festival of lights: sweets and snacks.", ["laddu", "halwa", "gulab", "jamun", "barfi", "murukku", "mysore pak", "kheer", "snack", "sweet"]),
    "onam": ("Onam", "Kerala harvest feast (sadya).", ["avial", "sambar", "payasam", "olan", "thoran", "pachadi", "rasam", "rice"]),
    "ugadi": ("Ugadi / Tamil New Year", "New-year dishes with a mix of tastes.", ["pachadi", "payasam", "obbattu", "holige", "mango", "rice", "puliyodarai"]),
    "navratri": ("Navratri", "Often vegetarian, many families cook sundal and sweets.", ["sundal", "kheer", "payasam", "sabudana", "kuttu", "fruit", "halwa"]),
    "eid": ("Eid", "Festive biryani, kebabs and sweets.", ["biryani", "kebab", "korma", "sheer", "kheer", "haleem", "seviyan", "pulao"]),
    "christmas": ("Christmas", "Cakes, roasts and festive bakes.", ["cake", "roast", "cookie", "pudding", "chicken", "stew", "pie"]),
    "holi": ("Holi", "Sweets and snacks for sharing.", ["gujiya", "thandai", "dahi", "vada", "pakora", "laddu", "halwa", "malpua"]),
    "ganesh": ("Ganesh Chaturthi", "Modak and offering sweets.", ["modak", "kozhukattai", "puran", "laddu", "payasam", "sundal"]),
}


def core_ingredients(names, max_staples=True):
    """Ingredient names that are not kitchen basics."""
    return [n for n in names if not max_staples or calc.norm_name(n) not in calc.STAPLES]


def keyword_hit(card, ing_names, keywords):
    hay = " ".join([card.get("name") or "", card.get("description") or "", " ".join(ing_names)]).lower()
    return sum(1 for k in keywords if k in hay)


def _catalogue(limit=400):
    """Visible recipe cards plus {recipe_id: [ingredient names]}."""
    cards = visible_cards(limit=limit)
    names = {}
    if cards:
        ids = [c["id"] for c in cards]
        rows = db.query("SELECT ri.recipe_id, i.name FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                        "WHERE ri.recipe_id IN ({})".format(",".join(["%s"] * len(ids))), ids)
        for r in rows:
            names.setdefault(r["recipe_id"], []).append(r["name"])
    return cards, names


def _pantry_names():
    return [r["name"] for r in db.query("SELECT name FROM pantry_items WHERE user_id=%s AND quantity>0", (g.uid,))]


def _int_arg(name, default, lo, hi):
    try:
        return max(lo, min(hi, int(request.args.get(name, default))))
    except (TypeError, ValueError):
        raise ApiError(400, f"'{name}' must be a number.")


@bp.get("/options")
@login_required
def options():
    return ok({"moods": [{"key": k, "label": v[0], "why": v[1]} for k, v in MOODS.items()],
               "festivals": [{"key": k, "label": v[0], "note": v[1]} for k, v in FESTIVALS.items()]})


@bp.get("/emergency")
@login_required
def emergency():
    """Recipes needing at most N non-basic ingredients. Marks which of them are already in the pantry."""
    n = _int_arg("max", 3, 1, 6)
    cards, names = _catalogue()
    have = _pantry_names() if request.args.get("pantry") == "1" else []
    out = []
    for c in cards:
        ing = names.get(c["id"], [])
        core = core_ingredients(ing)
        if not ing or len(core) > n or not core:
            continue
        missing = [x for x in core if not any(calc.names_match(h, x) for h in have)] if have else core
        c["core"], c["missing"] = core, missing
        out.append(c)
    out.sort(key=lambda c: (len(c["missing"]), len(c["core"]), c.get("total_time") or 999))
    return ok(out[:24], total=len(out), pantry_used=bool(have))


@bp.get("/mood")
@login_required
def mood():
    key = request.args.get("mood", "")
    if key not in MOODS:
        raise ApiError(400, "Pick a mood from the list.")
    label, why, max_t, kws = MOODS[key]
    cards, names = _catalogue()
    out = []
    for c in cards:
        if max_t and (c.get("total_time") or 0) > max_t:
            continue
        hits = keyword_hit(c, names.get(c["id"], []), kws)
        if hits:
            c["score"] = hits
            out.append(c)
    out.sort(key=lambda c: (-c["score"], c.get("total_time") or 999))
    return ok(out[:18], total=len(out), mood=label, why=why, max_time=max_t, method="rules")


@bp.get("/festival")
@login_required
def festival():
    key = request.args.get("festival", "")
    if key not in FESTIVALS:
        raise ApiError(400, "Pick a festival from the list.")
    label, note, kws = FESTIVALS[key]
    cards, names = _catalogue()
    out = []
    for c in cards:
        hits = keyword_hit(c, names.get(c["id"], []), kws)
        if hits:
            c["score"] = hits
            out.append(c)
    out.sort(key=lambda c: (-c["score"], c["name"]))
    return ok(out[:18], total=len(out), festival=label, note=note, method="rules")


def _sub_lookup_name(text):
    """'Ghee or vegetable oil' -> 'ghee'. Only the first option is priced."""
    t = text.lower()
    for sep in (" or ", " / ", " + ", " (", ","):
        t = t.split(sep)[0]
    return t.strip()


@bp.get("/cost/<int:rid>")
@login_required
def cost_compare(rid):
    """Per-ingredient cost of a recipe plus substitutes. A substitute is priced only when it matches a known ingredient price."""
    r = db.query("SELECT id, name, base_servings FROM recipes r WHERE id=%s AND (user_id IS NULL OR user_id=%s)", (rid, g.uid), one=True)
    if not r:
        raise ApiError(404, "Recipe not found.")
    rows = db.query("SELECT i.name, ri.quantity, ri.unit FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                    "WHERE ri.recipe_id=%s ORDER BY ri.sort_order, ri.id", (rid,))
    items, total = [], 0.0
    for it in rows:
        ing = calc.find_ingredient(it["name"])
        cost = 0.0
        if ing:
            try:
                cost = calc.price_of(ing, float(it["quantity"]), it["unit"])
            except Exception:
                cost = 0.0
        entry = {"name": it["name"], "quantity": float(it["quantity"]), "unit": it["unit"], "cost": round(cost, 2), "subs": []}
        for label, how in find_substitutes(it["name"])[:3]:
            sub = {"name": label, "how": how, "cost": None, "saving": None}
            row = calc.find_ingredient(_sub_lookup_name(label))
            if row and ing:
                try:
                    sc = calc.price_of(row, float(it["quantity"]), it["unit"])
                    sub["cost"], sub["saving"] = round(sc, 2), round(cost - sc, 2)
                except Exception:
                    pass
            entry["subs"].append(sub)
        total += cost
        items.append(entry)
    items.sort(key=lambda x: -x["cost"])
    servings = max(float(r["base_servings"] or 1), 1)
    return ok({"recipe": r["name"], "servings": servings, "total": round(total, 2), "per_serving": round(total / servings, 2),
               "items": items, "note": "Costs are estimates from average prices in the ingredient table. Unknown ingredients count as 0."})
