from datetime import date, timedelta
from flask import Blueprint, g
from .. import db
from ..constants import DIETS, MEAL_TYPES, DIFFICULTIES
from ..utils import ApiError, ok, get_json, login_required, v_str, v_num, v_int, v_choice, v_list
from ..services import ai, ai_features as F

bp = Blueprint("ai", __name__, url_prefix="/api/ai")


def _ingredients(d, required=True):
    items = [str(x).strip()[:80] for x in v_list(d, "ingredients", max_items=40) if isinstance(x, (str, int, float)) and str(x).strip()]
    if required and not items:
        raise ApiError(400, "Enter at least one ingredient.")
    return items


def _params(d, leftover=False, require_ing=True):
    return {
        "ingredients": _ingredients(d, require_ing), "diet": v_choice(d, "diet", ["any"] + DIETS, default="any"),
        "cuisine": v_choice(d, "cuisine", ["", "Indian", "Chinese", "Italian", "Continental"], default=""),
        "meal_type": v_choice(d, "meal_type", [""] + MEAL_TYPES, default=""), "servings": v_int(d, "servings", minimum=1, maximum=50, default=2, label="Servings"),
        "max_time": v_int(d, "max_time", minimum=5, maximum=600, default=None, label="Max time"),
        "difficulty": v_choice(d, "difficulty", [""] + DIFFICULTIES, default=""), "leftover": leftover, "avoid": [],
    }


@bp.get("/status")
@login_required
def status():
    return ok(ai.status())


@bp.post("/generate-recipe")
@login_required
def generate_recipe():
    return ok(F.generate_recipe(g.uid, _params(get_json())))


@bp.post("/leftovers")
@login_required
def leftovers():
    return ok(F.generate_recipe(g.uid, _params(get_json(), leftover=True)))


@bp.post("/budget-chef")
@login_required
def budget_chef():
    d = get_json()
    p = {"budget": v_num(d, "budget", required=True, minimum=10, maximum=1000000, label="Budget"),
         "servings": v_int(d, "servings", minimum=1, maximum=50, default=2, label="Servings"),
         "diet": v_choice(d, "diet", ["any"] + DIETS, default="any"), "meal_type": v_choice(d, "meal_type", [""] + MEAL_TYPES, default=""),
         "cuisine": v_choice(d, "cuisine", ["", "Indian", "Chinese", "Italian", "Continental"], default="")}
    return ok(F.budget_chef(g.uid, p))


@bp.post("/zero-waste")
@login_required
def zero_waste():
    rows = db.query("SELECT name FROM pantry_items WHERE user_id=%s AND quantity>0 AND expiry_date IS NOT NULL AND expiry_date BETWEEN CURDATE() AND %s ORDER BY expiry_date LIMIT 8",
                    (g.uid, date.today() + timedelta(days=5)))
    names = [r["name"] for r in rows]
    if not names:
        raise ApiError(400, "Nothing in your pantry expires in the next 5 days - nice and fresh!")
    p = {"ingredients": names, "diet": "any", "cuisine": "", "meal_type": "", "servings": 2, "max_time": None, "difficulty": "", "leftover": False,
         "avoid": [], "expiring": names}
    out = F.generate_recipe(g.uid, p)
    out["expiring_items"] = names
    return ok(out)


@bp.post("/substitute")
@login_required
def substitute():
    d = get_json()
    return ok(F.substitute(g.uid, v_str(d, "ingredient", required=True, max_len=80, label="Ingredient"), v_str(d, "context", max_len=200),
                           v_choice(d, "diet", ["any"] + DIETS, default="any")))


@bp.post("/assistant")
@login_required
def assistant():
    d = get_json()
    msg = v_str(d, "message", required=True, max_len=1500, label="Message")
    hist = d.get("history") if isinstance(d.get("history"), list) else []
    rid = v_int(d, "recipe_id", default=None)
    return ok(F.assistant_reply(g.uid, msg, hist, rid))
