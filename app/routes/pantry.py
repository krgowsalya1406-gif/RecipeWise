from datetime import date, timedelta
from flask import Blueprint, request, g
from .. import db
from ..constants import CATEGORIES
from ..utils import ApiError, ok, get_json, login_required, v_str, v_num, v_date, owned_or_404, v_choice
from ..services import calc
from .recipes import visible_cards

bp = Blueprint("pantry", __name__, url_prefix="/api/pantry")
SOON_DAYS = 3


def _decorate(r):
    today = date.today()
    r["days_left"] = (r["expiry_date"] - today).days if r["expiry_date"] else None
    r["expired"] = r["days_left"] is not None and r["days_left"] < 0
    r["expiring_soon"] = r["days_left"] is not None and 0 <= r["days_left"] <= SOON_DAYS
    r["low_stock"] = float(r["min_quantity"]) > 0 and float(r["quantity"]) <= float(r["min_quantity"])
    return r


def _clean_unit(u):
    n = calc.norm_unit(u)
    if n in calc.VOL_ML or n in calc.WT_G or n == "piece":
        return n
    return (str(u).strip().lower() or "piece")[:20]


def _payload(d, existing=None):
    name = calc.norm_name(v_str(d, "name", required=True, max_len=120, label="Item name"))
    cat = v_str(d, "category", max_len=40)
    if not cat:
        row = calc.find_ingredient(name)
        cat = row["category"] if row else calc.guess_category(name)
    if cat not in CATEGORIES:
        raise ApiError(400, "Unknown category.")
    return (name, cat, v_num(d, "quantity", required=True, minimum=0, maximum=1000000, label="Quantity"), _clean_unit(d.get("unit") or "piece"),
            v_num(d, "min_quantity", minimum=0, maximum=1000000, default=0, label="Low-stock level"), v_date(d, "expiry_date"))


@bp.get("/categories")
@login_required
def categories():
    return ok(CATEGORIES)


@bp.get("")
@login_required
def list_items():
    sql, args = "SELECT * FROM pantry_items WHERE user_id=%s", [g.uid]
    if request.args.get("category"):
        sql += " AND category=%s"
        args.append(request.args["category"])
    q = request.args.get("q", "").strip()[:80]
    if q:
        sql += " AND name LIKE %s"
        args.append("%" + q.replace("%", "\\%").replace("_", "\\_") + "%")
    rows = [_decorate(r) for r in db.query(sql + " ORDER BY (expiry_date IS NULL), expiry_date, name", args)]
    status = request.args.get("status")
    if status == "low":
        rows = [r for r in rows if r["low_stock"]]
    elif status == "expiring":
        rows = [r for r in rows if r["expiring_soon"]]
    elif status == "expired":
        rows = [r for r in rows if r["expired"]]
    return ok(rows)


@bp.post("")
@login_required
def add_item():
    name, cat, qty, unit, minq, exp = _payload(get_json())
    iid = db.execute("INSERT INTO pantry_items (user_id, name, category, quantity, unit, min_quantity, expiry_date) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (g.uid, name, cat, qty, unit, minq, exp))
    return ok(_decorate(db.query("SELECT * FROM pantry_items WHERE id=%s", (iid,), one=True)), 201)


@bp.put("/<int:iid>")
@login_required
def update_item(iid):
    owned_or_404("pantry_items", iid, g.uid)
    name, cat, qty, unit, minq, exp = _payload(get_json())
    db.execute("UPDATE pantry_items SET name=%s, category=%s, quantity=%s, unit=%s, min_quantity=%s, expiry_date=%s WHERE id=%s AND user_id=%s",
               (name, cat, qty, unit, minq, exp, iid, g.uid))
    return ok(_decorate(db.query("SELECT * FROM pantry_items WHERE id=%s", (iid,), one=True)))


@bp.patch("/<int:iid>/quantity")
@login_required
def adjust_quantity(iid):
    row = owned_or_404("pantry_items", iid, g.uid)
    d = get_json()
    q = v_num(d, "quantity", required=True, minimum=0, maximum=1000000)
    db.execute("UPDATE pantry_items SET quantity=%s WHERE id=%s AND user_id=%s", (q, iid, g.uid))
    from ..services import predict
    predict.record_use(g.uid, row["name"], row["unit"], float(row["quantity"]) - q)
    return ok(_decorate(db.query("SELECT * FROM pantry_items WHERE id=%s", (iid,), one=True)))


@bp.delete("/<int:iid>")
@login_required
def delete_item(iid):
    owned_or_404("pantry_items", iid, g.uid)
    db.execute("DELETE FROM pantry_items WHERE id=%s AND user_id=%s", (iid, g.uid))
    return ok({"deleted": iid})


def pantry_alerts(uid):
    rows = [_decorate(r) for r in db.query("SELECT * FROM pantry_items WHERE user_id=%s", (uid,))]
    return {"expired": [r for r in rows if r["expired"]], "expiring": sorted([r for r in rows if r["expiring_soon"]], key=lambda r: r["days_left"]),
            "low": [r for r in rows if r["low_stock"]], "total_items": len(rows)}


@bp.get("/alerts")
@login_required
def alerts():
    return ok(pantry_alerts(g.uid))


def rank_by_pantry(have, priority=None, limit=12):
    cards = visible_cards()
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
        c["missing"] = missing
        c["used"] = used
        c["uses_priority"] = [p for p in (priority or []) if any(calc.names_match(p, n) for n in ing)]
        out.append(c)
    out.sort(key=lambda c: (-len(c["uses_priority"]), -len(c["used"]), -c["match_pct"], len(c["missing"])))
    return out[:limit]


@bp.get("/recommendations")
@login_required
def recommendations():
    have = [r["name"] for r in db.query("SELECT name FROM pantry_items WHERE user_id=%s AND quantity>0 AND (expiry_date IS NULL OR expiry_date>=CURDATE())", (g.uid,))]
    if not have:
        return ok([], message="Add ingredients to your pantry to get recipe recommendations.")
    return ok(rank_by_pantry(have))


@bp.get("/zero-waste")
@login_required
def zero_waste():
    cutoff = date.today() + timedelta(days=5)
    exp = db.query("SELECT * FROM pantry_items WHERE user_id=%s AND quantity>0 AND expiry_date IS NOT NULL AND expiry_date<=%s AND expiry_date>=CURDATE() "
                   "ORDER BY expiry_date", (g.uid, cutoff))
    exp = [_decorate(r) for r in exp]
    have = [r["name"] for r in db.query("SELECT name FROM pantry_items WHERE user_id=%s AND quantity>0 AND (expiry_date IS NULL OR expiry_date>=CURDATE())", (g.uid,))]
    pri = [r["name"] for r in exp]
    recipes = [r for r in rank_by_pantry(have, pri, 24) if r["uses_priority"]][:8] if pri else []
    return ok({"expiring_items": exp, "recipes": recipes})
