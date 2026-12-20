from flask import Blueprint, g
from .. import db
from ..constants import CATEGORIES
from ..utils import ApiError, ok, get_json, login_required, v_str, v_num, v_int, owned_or_404, v_choice
from ..services import calc, planner as P
from ..services.recipe_store import load_recipe

bp = Blueprint("grocery", __name__, url_prefix="/api/grocery")


def list_detail(lid, uid):
    lst = owned_or_404("shopping_lists", lid, uid)
    items = db.query("SELECT * FROM shopping_list_items WHERE list_id=%s ORDER BY purchased, FIELD(category, %s), name" % ("%s", ",".join(["%s"] * len(CATEGORIES))), [lid] + CATEGORIES)
    for i in items:
        i["purchased"] = bool(i["purchased"])
    est = round(sum(float(i["est_price"]) for i in items), 2)
    bought = round(sum(float(i["est_price"]) for i in items if i["purchased"]), 2)
    lst["items"] = items
    lst["totals"] = {"items": len(items), "purchased": sum(1 for i in items if i["purchased"]), "estimated": est, "spent": bought, "remaining": round(est - bought, 2)}
    return lst


def _price_guess(name, qty, unit):
    ing = calc.find_ingredient(name)
    if ing and float(ing["price"] or 0) > 0:
        return round(calc.price_of(ing, qty, unit), 2), ing["category"]
    return 0.0, (ing["category"] if ing else calc.guess_category(name))


def _clean_unit(u):
    n = calc.norm_unit(u)
    return n if (n in calc.VOL_ML or n in calc.WT_G or n == "piece") else ((str(u).strip().lower() or "piece")[:20])


@bp.get("/lists")
@login_required
def lists():
    rows = db.query("SELECT l.id, l.name, l.meal_plan_id, l.created_at, COUNT(i.id) AS items, COALESCE(SUM(i.purchased),0) AS purchased, "
                    "COALESCE(SUM(i.est_price),0) AS estimated FROM shopping_lists l LEFT JOIN shopping_list_items i ON i.list_id=l.id "
                    "WHERE l.user_id=%s GROUP BY l.id ORDER BY l.id DESC", (g.uid,))
    return ok(rows)


@bp.post("/lists")
@login_required
def create_list():
    lid = db.execute("INSERT INTO shopping_lists (user_id, name) VALUES (%s,%s)", (g.uid, v_str(get_json(), "name", max_len=120, default="My shopping list")))
    return ok(list_detail(lid, g.uid), 201)


@bp.get("/lists/<int:lid>")
@login_required
def get_list(lid):
    return ok(list_detail(lid, g.uid))


@bp.put("/lists/<int:lid>")
@login_required
def rename_list(lid):
    owned_or_404("shopping_lists", lid, g.uid)
    db.execute("UPDATE shopping_lists SET name=%s WHERE id=%s", (v_str(get_json(), "name", required=True, max_len=120, label="List name"), lid))
    return ok(list_detail(lid, g.uid))


@bp.delete("/lists/<int:lid>")
@login_required
def delete_list(lid):
    owned_or_404("shopping_lists", lid, g.uid)
    db.execute("DELETE FROM shopping_lists WHERE id=%s", (lid,))
    return ok({"deleted": lid})


@bp.post("/lists/<int:lid>/items")
@login_required
def add_item(lid):
    owned_or_404("shopping_lists", lid, g.uid)
    d = get_json()
    name = calc.norm_name(v_str(d, "name", required=True, max_len=120, label="Item name"))
    qty = v_num(d, "quantity", minimum=0.01, maximum=1000000, default=1, label="Quantity")
    unit = _clean_unit(d.get("unit") or "piece")
    est, cat = _price_guess(name, qty, unit)
    if d.get("est_price") not in (None, ""):
        est = v_num(d, "est_price", minimum=0, maximum=10000000, label="Price")
    if d.get("category") in CATEGORIES:
        cat = d["category"]
    db.execute("INSERT INTO shopping_list_items (list_id, name, quantity, unit, category, est_price) VALUES (%s,%s,%s,%s,%s,%s)", (lid, name, qty, unit, cat, est))
    return ok(list_detail(lid, g.uid), 201)


def _item(lid, iid):
    row = db.query("SELECT i.* FROM shopping_list_items i JOIN shopping_lists l ON l.id=i.list_id WHERE i.id=%s AND i.list_id=%s AND l.user_id=%s", (iid, lid, g.uid), one=True)
    if not row:
        raise ApiError(404, "Item not found.")
    return row


@bp.put("/lists/<int:lid>/items/<int:iid>")
@login_required
def update_item(lid, iid):
    row = _item(lid, iid)
    d = get_json()
    name = calc.norm_name(v_str(d, "name", max_len=120, default=row["name"]))
    qty = v_num(d, "quantity", minimum=0.01, maximum=1000000, default=float(row["quantity"]), label="Quantity")
    unit = _clean_unit(d.get("unit") or row["unit"])
    cat = d.get("category") if d.get("category") in CATEGORIES else row["category"]
    if d.get("est_price") not in (None, ""):
        est = v_num(d, "est_price", minimum=0, maximum=10000000, label="Price")
    elif unit == row["unit"] and float(row["quantity"]) > 0 and float(row["est_price"]) > 0:
        est = round(float(row["est_price"]) / float(row["quantity"]) * qty, 2)  # keep unit price constant
    else:
        est = _price_guess(name, qty, unit)[0] or float(row["est_price"])
    purchased = 1 if d.get("purchased", row["purchased"]) else 0
    db.execute("UPDATE shopping_list_items SET name=%s, quantity=%s, unit=%s, category=%s, est_price=%s, purchased=%s WHERE id=%s",
               (name, qty, unit, cat, est, purchased, iid))
    return ok(list_detail(lid, g.uid))


@bp.post("/lists/<int:lid>/items/<int:iid>/toggle")
@login_required
def toggle(lid, iid):
    row = _item(lid, iid)
    db.execute("UPDATE shopping_list_items SET purchased=%s WHERE id=%s", (0 if row["purchased"] else 1, iid))
    return ok(list_detail(lid, g.uid))


@bp.delete("/lists/<int:lid>/items/<int:iid>")
@login_required
def delete_item(lid, iid):
    _item(lid, iid)
    db.execute("DELETE FROM shopping_list_items WHERE id=%s", (iid,))
    return ok(list_detail(lid, g.uid))


@bp.post("/lists/<int:lid>/clear-purchased")
@login_required
def clear_purchased(lid):
    owned_or_404("shopping_lists", lid, g.uid)
    db.execute("DELETE FROM shopping_list_items WHERE list_id=%s AND purchased=1", (lid,))
    return ok(list_detail(lid, g.uid))


@bp.post("/lists/<int:lid>/move-to-pantry")
@login_required
def move_to_pantry(lid):
    """Add purchased items to the pantry, then remove them from the list."""
    owned_or_404("shopping_lists", lid, g.uid)
    items = db.query("SELECT * FROM shopping_list_items WHERE list_id=%s AND purchased=1", (lid,))
    for i in items:
        db.execute("INSERT INTO pantry_items (user_id, name, category, quantity, unit) VALUES (%s,%s,%s,%s,%s)", (g.uid, i["name"], i["category"], i["quantity"], i["unit"]))
    db.execute("DELETE FROM shopping_list_items WHERE list_id=%s AND purchased=1", (lid,))
    out = list_detail(lid, g.uid)
    out["moved"] = len(items)
    return ok(out)


def _fill_list(lid, need, use_pantry, uid):
    pantry = db.query("SELECT * FROM pantry_items WHERE user_id=%s AND quantity>0 AND (expiry_date IS NULL OR expiry_date>=CURDATE())", (uid,)) if use_pantry else []
    skipped = []
    for e in need.values():
        ing, unit, value = e["ing"], e["unit"], e["value"]
        if use_pantry:
            for p in pantry:
                if calc.names_match(p["name"], ing["name"]) and calc.norm_name(p["name"]) == calc.norm_name(ing["name"]) or calc.names_match(p["name"], ing["name"]):
                    have = calc.canonical(ing, float(p["quantity"]), p["unit"])[1]
                    take = min(have, value)
                    value -= take
                    if take > 0:
                        skipped.append(ing["name"])
                    if value <= 0.5:
                        break
        if value <= 0.5:
            continue
        qty, u = calc.fmt_canonical(unit, value)
        price = round(calc.price_of(ing, qty, u), 2) if float(ing["price"] or 0) > 0 else 0
        db.execute("INSERT INTO shopping_list_items (list_id, name, quantity, unit, category, est_price) VALUES (%s,%s,%s,%s,%s,%s)",
                   (lid, ing["name"], qty, u, ing["category"], price))
    return sorted(set(skipped))


@bp.post("/from-plan")
@login_required
def from_plan():
    d = get_json()
    pid = v_int(d, "plan_id", required=True)
    plan = owned_or_404("meal_plans", pid, g.uid)
    pairs = [(r["recipe_id"], float(r["servings"])) for r in db.query("SELECT recipe_id, servings FROM meal_plan_items WHERE plan_id=%s AND recipe_id IS NOT NULL", (pid,))]
    if not pairs:
        raise ApiError(400, "This meal plan has no meals.")
    lid = db.execute("INSERT INTO shopping_lists (user_id, name, meal_plan_id) VALUES (%s,%s,%s)", (g.uid, v_str(d, "name", max_len=120, default=f"Groceries - {plan['name']}"[:120]), pid))
    skipped = _fill_list(lid, P.aggregate_ingredients(pairs), bool(d.get("use_pantry", True)), g.uid)
    out = list_detail(lid, g.uid)
    out["covered_by_pantry"] = skipped
    return ok(out, 201)


@bp.post("/from-recipe")
@login_required
def from_recipe():
    d = get_json()
    rid = v_int(d, "recipe_id", required=True)
    r = load_recipe(rid, g.uid)
    if not r:
        raise ApiError(404, "Recipe not found.")
    sv = v_num(d, "servings", minimum=0.25, maximum=1000, default=r["base_servings"])
    lid = d.get("list_id")
    if lid:
        owned_or_404("shopping_lists", int(lid), g.uid)
        lid = int(lid)
    else:
        lid = db.execute("INSERT INTO shopping_lists (user_id, name) VALUES (%s,%s)", (g.uid, f"Groceries - {r['name']}"[:120]))
    skipped = _fill_list(lid, P.aggregate_ingredients([(rid, sv)]), bool(d.get("use_pantry", False)), g.uid)
    out = list_detail(lid, g.uid)
    out["covered_by_pantry"] = skipped
    return ok(out, 201)
