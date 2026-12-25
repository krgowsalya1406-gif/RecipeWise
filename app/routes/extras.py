"""Recipe import, fridge photo scan and food-waste tracking."""
import os
import re
from datetime import datetime, timedelta

from flask import Blueprint, g

from .. import db
from ..utils import ApiError, ok, get_json, login_required, v_str, v_choice, owned_or_404
from ..services import ai, calc, importer

bp = Blueprint("extras", __name__, url_prefix="/api")


@bp.post("/import-recipe")
@login_required
def import_recipe():
    url = v_str(get_json(), "url", required=True, max_len=1000, label="Recipe link")
    recipe = importer.extract_recipe(importer.fetch_page(url))
    if not recipe:
        raise ApiError(400, "No recipe details were found on that page. Try another recipe site.")
    return ok(recipe)


@bp.post("/scan-fridge")
@login_required
def scan_fridge():
    image = get_json().get("image")
    m = re.match(r"^data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=]+)$", image) if isinstance(image, str) else None
    if not m:
        raise ApiError(400, "Choose a JPG, PNG or WebP photo.")
    p = ai.provider()
    if not p:
        raise ApiError(503, "Photo scanning needs an AI key on the server. You can still type your ingredients.")
    prompt = ('List the food ingredients visible in this photo. Reply with JSON only: {"ingredients": ["tomato", "onion"]}. '
              "Use short lowercase names. Use an empty list if there is no food.")
    if p == "anthropic":
        picture = {"type": "image", "source": {"type": "base64", "media_type": m.group(1), "data": m.group(2)}}
    else:
        picture = {"type": "image_url", "image_url": {"url": image}}
    try:
        out = ai.extract_json(ai.complete("You identify ingredients in kitchen photos.",
                                          [{"role": "user", "content": [picture, {"type": "text", "text": prompt}]}], max_tokens=600))
    except ai.AIError:
        raise ApiError(502, "The photo could not be scanned. Please try again.")
    items = out.get("ingredients") if isinstance(out, dict) else None
    names = [x.strip().lower()[:80] for x in (items or []) if isinstance(x, str) and x.strip()]
    return ok(list(dict.fromkeys(names))[:40])


def _ensure_waste_table():
    """Create the table on first use, so databases set up before this feature also work."""
    path = db.schema_path()
    with open(path, encoding="utf-8") as f:
        sql = f.read()
    stmt = re.search(r"CREATE TABLE IF NOT EXISTS food_log \(.*?\n\)[^;]*;", sql, re.S).group(0)
    db.execute(stmt.rstrip(";"))


@bp.post("/waste/<int:iid>")
@login_required
def log_outcome(iid):
    """Mark a pantry item as used up or thrown away, then remove it from the pantry."""
    _ensure_waste_table()
    item = owned_or_404("pantry_items", iid, g.uid)
    outcome = v_choice(get_json(), "outcome", ["used", "wasted"], default=None)
    if not outcome:
        raise ApiError(400, "Choose used or wasted.")
    _, value = calc.estimate_recipe([{"name": item["name"], "quantity": item["quantity"], "unit": item["unit"]}], 1)
    # delete first: a repeated click finds nothing to delete and is not counted twice
    if not db.execute_rowcount("DELETE FROM pantry_items WHERE id=%s AND user_id=%s", (iid, g.uid)):
        raise ApiError(404, "Item not found.")
    db.execute("INSERT INTO food_log (user_id, name, quantity, unit, outcome, est_value) VALUES (%s,%s,%s,%s,%s,%s)",
               (g.uid, item["name"], item["quantity"], item["unit"], outcome, value))
    return ok({"logged": outcome})


@bp.get("/waste")
@login_required
def waste_summary():
    _ensure_waste_table()
    since = datetime.now() - timedelta(days=30)
    rows = db.query("SELECT name, quantity, unit, outcome, est_value FROM food_log WHERE user_id=%s AND created_at>=%s ORDER BY id DESC",
                    (g.uid, since))
    totals = {k: {"items": 0, "value": 0.0} for k in ("used", "wasted")}
    wasted = {}
    for r in rows:
        t = totals[r["outcome"]]
        t["items"] += 1
        t["value"] = round(t["value"] + float(r["est_value"]), 2)
        if r["outcome"] == "wasted":
            wasted[r["name"]] = wasted.get(r["name"], 0) + 1
    count = len(rows)
    return ok({**totals, "used_percent": round(100 * totals["used"]["items"] / count) if count else None,
               "most_wasted": sorted(wasted, key=lambda n: -wasted[n])[:3]})
