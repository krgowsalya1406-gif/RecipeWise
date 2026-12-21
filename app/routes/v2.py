"""RecipeWise AI 2.0 routes: family profiles, regional cuisine, recipe importer, fridge + receipt scanner, waste dashboard.
Every query is scoped to the logged-in user (g.uid); user input is only ever passed as bound parameters."""
from datetime import date, timedelta
from flask import Blueprint, g, request
from .. import db
from ..constants import DIETS, CATEGORIES, diets_allowed
from ..utils import ApiError, ok, get_json, login_required, v_str, v_num, v_date, v_choice, v_list, owned_or_404, csv_list
from ..services import ai, calc, vision, importer, predict
from ..services.ai import AIError
from .recipes import visible_cards

bp = Blueprint("v2", __name__, url_prefix="/api")

FAMILY_DIETS = ["any"] + DIETS
STRICTNESS = {"any": 0, "non-vegetarian": 0, "vegetarian": 1, "vegan": 2}


# ================================================================== family profiles
def _csv_field(d, key, label):
    raw = d.get(key, "")
    items = raw if isinstance(raw, list) else csv_list(str(raw or ""))
    items = [str(x).strip().lower()[:40] for x in items if str(x).strip()][:20]
    return ", ".join(items)[:255]


def _member_payload(d):
    return (v_str(d, "name", required=True, max_len=80, label="Name"), v_choice(d, "diet", FAMILY_DIETS, default="any"),
            _csv_field(d, "allergies", "Allergies"), _csv_field(d, "dislikes", "Dislikes"), _csv_field(d, "favourites", "Favourites"),
            v_str(d, "notes", max_len=300))


def _member_out(r):
    r["allergies"], r["dislikes"], r["favourites"] = csv_list(r["allergies"]), csv_list(r["dislikes"]), csv_list(r["favourites"])
    return r


@bp.get("/family")
@login_required
def family_list():
    return ok([_member_out(r) for r in db.query("SELECT * FROM family_members WHERE user_id=%s ORDER BY id", (g.uid,))])


@bp.post("/family")
@login_required
def family_add():
    if db.query("SELECT COUNT(*) AS c FROM family_members WHERE user_id=%s", (g.uid,), one=True)["c"] >= 12:
        raise ApiError(400, "You can add up to 12 family members.")
    mid = db.execute("INSERT INTO family_members (user_id, name, diet, allergies, dislikes, favourites, notes) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (g.uid,) + _member_payload(get_json()))
    return ok(_member_out(db.query("SELECT * FROM family_members WHERE id=%s AND user_id=%s", (mid, g.uid), one=True)), 201)


@bp.put("/family/<int:mid>")
@login_required
def family_update(mid):
    owned_or_404("family_members", mid, g.uid)
    db.execute("UPDATE family_members SET name=%s, diet=%s, allergies=%s, dislikes=%s, favourites=%s, notes=%s WHERE id=%s AND user_id=%s",
               _member_payload(get_json()) + (mid, g.uid))
    return ok(_member_out(db.query("SELECT * FROM family_members WHERE id=%s AND user_id=%s", (mid, g.uid), one=True)))


@bp.delete("/family/<int:mid>")
@login_required
def family_delete(mid):
    owned_or_404("family_members", mid, g.uid)
    db.execute("DELETE FROM family_members WHERE id=%s AND user_id=%s", (mid, g.uid))
    return ok({"deleted": mid})


def _recipe_ingredient_names(ids):
    names = {}
    if ids:
        for r in db.query("SELECT ri.recipe_id, i.name FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id "
                          "WHERE ri.recipe_id IN ({})".format(",".join(["%s"] * len(ids))), ids):
            names.setdefault(r["recipe_id"], []).append(r["name"].lower())
    return names


def pick_for(profile, cards, names, meal_type="", limit=6):
    """Recipes that fit a profile {diet, allergies, dislikes, favourites}; favourites rank first. Allergy matching is by
    ingredient NAME only, so the UI always tells people to double-check labels."""
    ok_diets = diets_allowed(profile["diet"])
    avoid = [a.lower() for a in profile["allergies"] + profile["dislikes"] if a]
    out = []
    for c in cards:
        if c["diet_type"] not in ok_diets or (meal_type and c["meal_type"] != meal_type):
            continue
        ing = names.get(c["id"], [])
        if not ing or any(a in n for a in avoid for n in ing):
            continue
        fav = sum(1 for f in profile.get("favourites", []) if any(f.lower() in n for n in ing) or f.lower() in c["name"].lower())
        out.append((-fav, c["total_time"], c))
    out.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in out[:limit]]


def combine(members):
    diet = max((m["diet"] for m in members), key=lambda d: STRICTNESS.get(d, 0), default="any")
    uniq = lambda k: sorted({x for m in members for x in m[k]})
    return {"diet": diet, "allergies": uniq("allergies"), "dislikes": uniq("dislikes"), "favourites": uniq("favourites")}


@bp.get("/family/recommendations")
@login_required
def family_recommendations():
    members = [_member_out(r) for r in db.query("SELECT * FROM family_members WHERE user_id=%s ORDER BY id", (g.uid,))]
    if not members:
        raise ApiError(400, "Add at least one family member first.")
    meal = request.args.get("meal_type", "").strip()
    cards = visible_cards()
    names = _recipe_ingredient_names([c["id"] for c in cards])
    slim = lambda cs: [{k: c[k] for k in ("id", "name", "image_url", "diet_type", "meal_type", "total_time", "cuisine", "region", "difficulty")} for c in cs]
    shared = combine(members)
    return ok({"combined": {"profile": shared, "recipes": slim(pick_for(shared, cards, names, meal, 8))},
               "members": [{"id": m["id"], "name": m["name"], "recipes": slim(pick_for(m, cards, names, meal, 4))} for m in members],
               "disclaimer": "Matching uses ingredient names only. Always check labels and confirm allergies with a doctor."})


# ================================================================== regional cuisine
@bp.get("/regional")
@login_required
def regional():
    rows = db.query("SELECT r.region, r.cuisine, COUNT(*) AS recipes, MIN(r.total_time) AS fastest FROM recipes r "
                    "WHERE (r.user_id IS NULL OR r.user_id=%s) AND r.region <> '' GROUP BY r.region, r.cuisine ORDER BY r.cuisine, r.region", (g.uid,))
    return ok(rows)


# ================================================================== recipe importer
@bp.post("/import/preview")
@login_required
def import_preview():
    url = v_str(get_json(), "url", required=True, max_len=1000, label="Recipe link")
    try:
        return ok(importer.import_url(url))
    except importer.ImportError_ as e:
        raise ApiError(422, str(e))


# ================================================================== scanners
def _load_image(d):
    try:
        return vision.decode_data_url(d.get("image"))
    except ValueError as e:
        raise ApiError(400, str(e))


def _need_ai():
    if not ai.provider():
        raise ApiError(503, "Photo scanning needs an AI key with image support. Add ANTHROPIC_API_KEY or OPENAI_API_KEY in the server settings.",
                       needs_ai=True)


@bp.get("/scan/status")
@login_required
def scan_status():
    return ok({"available": bool(ai.provider()), **ai.status()})


@bp.post("/scan/fridge")
@login_required
def scan_fridge():
    _need_ai()
    media, b64 = _load_image(get_json())
    try:
        res = vision.scan_fridge(media, b64)
    except AIError as e:
        raise ApiError(502, "The AI could not read that photo. Try a clearer, well-lit picture. (" + str(e)[:120] + ")")
    res.update(mode="ai", model=ai.model_name(),
               note="Detected by an AI model from your photo. Quantities and shelf-life are estimates - please check them before saving.")
    return ok(res)


@bp.post("/scan/receipt")
@login_required
def scan_receipt():
    _need_ai()
    media, b64 = _load_image(get_json())
    try:
        res = vision.scan_receipt(media, b64)
    except AIError as e:
        raise ApiError(502, "The AI could not read that receipt. Try a flat, well-lit, full-width photo. (" + str(e)[:120] + ")")
    res.update(mode="ai", model=ai.model_name(), note="Read from your photo by an AI model - please verify every line before saving.")
    return ok(res)


def _clean_stock_items(d, with_price=False):
    items = []
    for i, it in enumerate(v_list(d, "items", max_items=80)):
        if not isinstance(it, dict):
            raise ApiError(400, "Each item must be an object.")
        name = calc.norm_name(v_str(it, "name", required=True, max_len=120, label=f"Item {i + 1} name"))
        q = v_num(it, "quantity", minimum=0.01, maximum=1000000, default=1, label=f"{name} quantity")
        u = calc.norm_unit(it.get("unit") or "piece")
        u = u if (u in calc.VOL_ML or u in calc.WT_G or u == "piece") else "piece"
        row = {"name": name, "quantity": q, "unit": u, "category": it.get("category") if it.get("category") in CATEGORIES else None,
               "expiry_date": v_date(it, "expiry_date")}
        if with_price:
            row["price"] = v_num(it, "price", minimum=0, maximum=10000000, default=0, label=f"{name} price")
        items.append(row)
    if not items:
        raise ApiError(400, "Add at least one item.")
    return items


def add_to_pantry(uid, items):
    """Merge into the user's pantry: same name + unit -> add to quantity; otherwise a new row."""
    n_new = n_merged = 0
    for it in items:
        cat = it["category"] or ((calc.find_ingredient(it["name"]) or {}).get("category")) or calc.guess_category(it["name"])
        row = db.query("SELECT id, expiry_date FROM pantry_items WHERE user_id=%s AND name=%s AND unit=%s ORDER BY id LIMIT 1", (uid, it["name"], it["unit"]), one=True)
        if row:
            db.execute("UPDATE pantry_items SET quantity=quantity+%s, expiry_date=COALESCE(%s, expiry_date) WHERE id=%s AND user_id=%s",
                       (it["quantity"], it["expiry_date"], row["id"], uid))
            n_merged += 1
        else:
            db.execute("INSERT INTO pantry_items (user_id, name, category, quantity, unit, min_quantity, expiry_date) VALUES (%s,%s,%s,%s,%s,0,%s)",
                       (uid, it["name"], cat, it["quantity"], it["unit"], it["expiry_date"]))
            n_new += 1
    return {"added": n_new, "merged": n_merged}


@bp.post("/scan/add-to-pantry")
@login_required
def scan_add_to_pantry():
    return ok(add_to_pantry(g.uid, _clean_stock_items(get_json())))


# ================================================================== receipts + spending
@bp.post("/receipts")
@login_required
def receipt_save():
    d = get_json()
    items = _clean_stock_items(d, with_price=True)
    purchased = v_date(d, "purchased_on", default=date.today())
    if purchased > date.today() + timedelta(days=1):
        raise ApiError(400, "The purchase date can't be in the future.")
    total = v_num(d, "total", minimum=0, maximum=100000000, default=None, label="Total")
    if total is None:
        total = round(sum(i["price"] for i in items), 2)
    rid = db.execute("INSERT INTO receipts (user_id, store, purchased_on, total, source) VALUES (%s,%s,%s,%s,%s)",
                     (g.uid, v_str(d, "store", max_len=120), purchased, total, v_choice(d, "source", ["scan", "manual"], default="scan")))
    for it in items:
        cat = it["category"] or ((calc.find_ingredient(it["name"]) or {}).get("category")) or calc.guess_category(it["name"])
        db.execute("INSERT INTO receipt_items (receipt_id, name, quantity, unit, price, category) VALUES (%s,%s,%s,%s,%s,%s)",
                   (rid, it["name"], it["quantity"], it["unit"], it["price"], cat))
    pantry = add_to_pantry(g.uid, items) if d.get("add_to_pantry") else None
    return ok({"id": rid, "total": total, "pantry": pantry}, 201)


@bp.get("/receipts")
@login_required
def receipt_list():
    rows = db.query("SELECT id, store, purchased_on, total, source FROM receipts WHERE user_id=%s ORDER BY purchased_on DESC, id DESC LIMIT 50", (g.uid,))
    for r in rows:
        r["items"] = db.query("SELECT name, quantity, unit, price, category FROM receipt_items WHERE receipt_id=%s ORDER BY id", (r["id"],))
    return ok(rows)


@bp.delete("/receipts/<int:rid>")
@login_required
def receipt_delete(rid):
    owned_or_404("receipts", rid, g.uid)
    db.execute("DELETE FROM receipts WHERE id=%s AND user_id=%s", (rid, g.uid))
    return ok({"deleted": rid})


def month_key(d):
    return d.strftime("%Y-%m") if hasattr(d, "strftime") else str(d)[:7]


def last_months(n=6, today=None):
    t = today or date.today()
    y, m, out = t.year, t.month, []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def spend_report(uid):
    months = last_months(6)
    start = date(int(months[0][:4]), int(months[0][5:]), 1)
    rows = db.query("SELECT purchased_on, total FROM receipts WHERE user_id=%s AND purchased_on>=%s", (uid, start))
    by_month = {m: 0.0 for m in months}
    for r in rows:
        k = month_key(r["purchased_on"])
        if k in by_month:
            by_month[k] += float(r["total"])
    cats = db.query("SELECT ri.category, SUM(ri.price) AS spent FROM receipt_items ri JOIN receipts r ON r.id=ri.receipt_id "
                    "WHERE r.user_id=%s AND r.purchased_on>=%s GROUP BY ri.category ORDER BY spent DESC", (uid, date.today().replace(day=1)))
    prefs = db.query("SELECT weekly_budget FROM user_preferences WHERE user_id=%s", (uid,), one=True)
    this = by_month[months[-1]]
    return ({"months": [{"month": m, "spent": round(by_month[m], 2)} for m in months],
               "this_month": round(this, 2), "categories_this_month": [{"category": c["category"], "spent": round(float(c["spent"] or 0), 2)} for c in cats],
               "monthly_budget_estimate": round(float(prefs["weekly_budget"]) * 52 / 12, 2) if prefs else None})


@bp.get("/receipts/report")
@login_required
def receipt_report():
    return ok(spend_report(g.uid))


# ================================================================== food waste + savings
OUTCOMES = ["used", "donated", "wasted"]


def _value_of(name, qty, unit):
    try:
        _, cost = calc.estimate_recipe([{"name": name, "quantity": float(qty), "unit": unit}], 1)
        return float(cost)
    except Exception:  # price lookup is only an estimate - never block logging on it
        return 0.0


@bp.post("/waste")
@login_required
def waste_log():
    d = get_json()
    outcome = v_choice(d, "outcome", OUTCOMES, required=True)
    pid = d.get("pantry_id")
    if pid:
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            raise ApiError(400, "pantry_id must be a number.")
        item = owned_or_404("pantry_items", pid, g.uid)
        name, qty, unit, expiry = item["name"], float(item["quantity"]), item["unit"], item["expiry_date"]
    else:
        name = v_str(d, "name", required=True, max_len=120, label="Item")
        qty = v_num(d, "quantity", required=True, minimum=0.01, maximum=1000000, label="Quantity")
        unit, expiry = calc.norm_unit(d.get("unit") or "piece"), None
    # Used/donated while still within 3 days of its date counts as "rescued from expiry".
    rescued = outcome in ("used", "donated") and expiry is not None and 0 <= (expiry - date.today()).days <= 3
    db.execute("INSERT INTO waste_log (user_id, name, quantity, unit, est_value, outcome) VALUES (%s,%s,%s,%s,%s,%s)",
               (g.uid, name, qty, unit, round(_value_of(name, qty, unit), 2), "rescued" if rescued else outcome))
    if pid:
        if outcome == "used":
            predict.record_use(g.uid, name, unit, qty)
        db.execute("DELETE FROM pantry_items WHERE id=%s AND user_id=%s", (pid, g.uid))
    return ok({"logged": name, "outcome": "rescued" if rescued else outcome}, 201)


@bp.get("/waste/dashboard")
@login_required
def waste_dashboard():
    first = date.today().replace(day=1)
    months = last_months(6)
    start = date(int(months[0][:4]), int(months[0][5:]), 1)
    logs = db.query("SELECT name, quantity, unit, est_value, outcome, created_at FROM waste_log WHERE user_id=%s AND created_at>=%s ORDER BY created_at DESC", (g.uid, start))
    month_logs = [l for l in logs if str(l["created_at"])[:10] >= first.isoformat()]

    def agg(rows, *outs):
        sel = [r for r in rows if r["outcome"] in outs]
        return {"count": len(sel), "value": round(sum(float(r["est_value"]) for r in sel), 2)}
    wasted_by_month = {m: 0.0 for m in months}
    for l in logs:
        k = str(l["created_at"])[:7]
        if l["outcome"] == "wasted" and k in wasted_by_month:
            wasted_by_month[k] += float(l["est_value"])
    pantry = db.query("SELECT name, quantity, unit, expiry_date FROM pantry_items WHERE user_id=%s", (g.uid,))
    today = date.today()
    expired = [p for p in pantry if p["expiry_date"] and p["expiry_date"] < today]
    soon = [p for p in pantry if p["expiry_date"] and 0 <= (p["expiry_date"] - today).days <= 3]
    fine = len(pantry) - len(expired)
    rescued, used, wasted, donated = (agg(month_logs, o) for o in ("rescued", "used", "wasted", "donated"))
    handled = rescued["count"] + used["count"] + donated["count"]
    total = handled + wasted["count"] + len(expired)
    spend = spend_report(g.uid)
    return ok({
        "this_month": {"rescued": rescued, "used": used, "donated": donated, "wasted": wasted,
                       "money_saved": rescued["value"]},
        "expired_now": [{"name": p["name"], "quantity": float(p["quantity"]), "unit": p["unit"], "days_ago": (today - p["expiry_date"]).days} for p in expired],
        "expiring_soon": [{"name": p["name"], "days_left": (p["expiry_date"] - today).days} for p in soon],
        "pantry_utilisation_pct": round(100 * fine / len(pantry)) if pantry else None,
        "sustainability_score": round(100 * handled / total) if total else None,
        "wasted_by_month": [{"month": m, "value": round(wasted_by_month[m], 2)} for m in months],
        "spend": {"this_month": spend["this_month"], "months": spend["months"]},
        "recent": [{"name": l["name"], "outcome": l["outcome"], "est_value": float(l["est_value"]), "date": str(l["created_at"])[:10]} for l in logs[:10]],
        "note": "Values are estimates from typical ingredient prices. 'Saved from expiry' counts items you used or donated within 3 days of their date.",
    })


# ================================================================== smart pantry predictions
@bp.get("/pantry/predictions")
@login_required
def pantry_predictions():
    return ok({"items": predict.predictions_for(g.uid),
               "note": "Estimated from your own usage history. Items with fewer than 2 logged uses over 3+ days are not predicted."})


@bp.post("/pantry/predictions/restock-list")
@login_required
def restock_list():
    items = _clean_stock_items(get_json())
    lid = db.execute("INSERT INTO shopping_lists (user_id, name) VALUES (%s,%s)", (g.uid, f"Restock - {date.today().isoformat()}"))
    for it in items:
        ing = calc.find_ingredient(it["name"])
        price = round(calc.price_of(ing, it["quantity"], it["unit"]), 2) if ing and float(ing["price"] or 0) > 0 else 0.0
        cat = it["category"] or (ing["category"] if ing else calc.guess_category(it["name"]))
        db.execute("INSERT INTO shopping_list_items (list_id, name, quantity, unit, category, est_price) VALUES (%s,%s,%s,%s,%s,%s)",
                   (lid, it["name"], it["quantity"], it["unit"], cat, price))
    return ok({"list_id": lid, "items": len(items)}, 201)
