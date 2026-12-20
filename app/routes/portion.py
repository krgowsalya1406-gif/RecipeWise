import math
from flask import Blueprint
from .. import db
from ..utils import ApiError, ok, get_json, login_required, v_num, v_str, v_list, v_choice
from ..services import calc

bp = Blueprint("portion", __name__, url_prefix="/api/portion")

TO_METRIC = {"tsp": "ml", "tbsp": "ml", "cup": "ml", "fl_oz": "ml", "oz": "g", "lb": "g"}


def _to_us(value, unit):
    """Friendly US display for metric units."""
    if unit == "ml":
        if value >= 59:
            return value / 236.588, "cup"
        if value >= 15:
            return value / 14.7868, "tbsp"
        return value / 4.92892, "tsp"
    if unit == "g" and value >= 28:
        if value >= 454:
            return value / 453.592, "lb"
        return value / 28.3495, "oz"
    if unit == "l":
        return value * 1000 / 236.588, "cup"
    if unit == "kg":
        return value * 1000 / 453.592, "lb"
    return value, unit


def _to_metric(value, unit):
    if unit in TO_METRIC:
        tgt = TO_METRIC[unit]
        v = calc.convert_units(value, unit, tgt)
        if tgt == "ml" and v >= 1000:
            return v / 1000, "l"
        if tgt == "g" and v >= 1000:
            return v / 1000, "kg"
        return v, tgt
    return value, unit


def _display(value, unit):
    if unit in ("tsp", "tbsp", "cup", "piece", "pinch", "fl_oz"):
        txt = calc.fmt_fraction(value)
    else:
        txt = calc.fmt_num(value, 1 if value < 100 else 0)
    return txt


@bp.post("/scale")
@login_required
def scale():
    d = get_json()
    orig = v_num(d, "original_servings", required=True, minimum=0.25, maximum=10000, label="Original servings")
    want = v_num(d, "desired_servings", required=True, minimum=0.25, maximum=10000, label="Desired servings")
    system = v_choice(d, "convert_system", ["none", "metric", "us"], default="none")
    buffer_pct = v_num(d, "buffer_percent", minimum=0, maximum=50, default=0, label="Buffer")
    items = v_list(d, "ingredients", max_items=80)
    if not items:
        raise ApiError(400, "Add at least one ingredient.")
    factor = want / orig * (1 + buffer_pct / 100.0)
    lines, tot_orig, tot_new, unknown_price = [], 0.0, 0.0, 0
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise ApiError(400, "Each ingredient must be an object.")
        name = v_str(it, "name", required=True, max_len=120, label=f"Ingredient {i + 1} name")
        try:
            q = calc.parse_quantity(it.get("quantity"))
        except (ValueError, TypeError, ZeroDivisionError):
            raise ApiError(400, f"'{name}': quantity must be a number or fraction like 1/2 or 1 1/2.")
        if q <= 0:
            raise ApiError(400, f"'{name}': quantity must be greater than zero.")
        unit = calc.norm_unit(it.get("unit"))
        shown_unit = unit if (unit in calc.VOL_ML or unit in calc.WT_G) else "piece"
        label_unit = (str(it.get("unit") or "").strip() or "piece")[:20]
        if shown_unit == "piece":
            label_unit = label_unit if label_unit.lower() not in ("", "piece") else "piece"
        ing = calc.find_ingredient(name)
        scaled = q * factor
        # price: user-entered total price for the original quantity wins, else estimated from the ingredient table
        price = None
        if it.get("price") not in (None, ""):
            price = v_num(it, "price", minimum=0, maximum=10000000, label=f"{name} price")
        elif ing and float(ing["price"] or 0) > 0:
            price = round(calc.price_of(ing, q, shown_unit), 2)
        line = {"name": name, "unit": label_unit if shown_unit == "piece" else shown_unit,
                "original_quantity": q, "original_display": _display(q, shown_unit),
                "scaled_quantity": scaled, "scaled_display": _display(scaled, shown_unit), "price_known": price is not None}
        # convert
        cv, cu = scaled, shown_unit
        if system == "metric":
            cv, cu = _to_metric(scaled, shown_unit)
        elif system == "us":
            cv, cu = _to_us(scaled, shown_unit)
        if cu != shown_unit:
            line["converted_display"] = _display(cv, cu)
            line["converted_unit"] = cu
        if shown_unit != "piece":
            # also offer a weight<->volume hint if density is known for this ingredient
            if ing and calc.unit_dim(shown_unit) == "vol":
                line["approx_grams"] = round(calc.convert_amount(ing, scaled, shown_unit)["g"], 0)
        if price is not None:
            line["original_cost"] = round(price, 2)
            line["scaled_cost"] = round(price * factor, 2)
            tot_orig += price
            tot_new += price * factor
        else:
            unknown_price += 1
        lines.append(line)
    return ok({
        "factor": round(factor, 4), "scale_text": f"x{calc.fmt_num(factor, 2)}", "original_servings": orig, "desired_servings": want,
        "lines": lines,
        "cost": {"original_total": round(tot_orig, 2), "scaled_total": round(tot_new, 2),
                 "original_per_serving": round(tot_orig / orig, 2), "scaled_per_serving": round(tot_new / want, 2),
                 "lines_without_price": unknown_price},
    })


@bp.post("/convert")
@login_required
def convert():
    d = get_json()
    v = v_num(d, "value", required=True, minimum=0, maximum=10000000, label="Value")
    fu, tu = v_str(d, "from_unit", required=True, max_len=20), v_str(d, "to_unit", required=True, max_len=20)
    ing = calc.find_ingredient(d["ingredient"]) if d.get("ingredient") else None
    try:
        res = calc.convert_units(v, fu, tu, ing)
    except ValueError as e:
        raise ApiError(400, str(e))
    return ok({"value": round(res, 3), "display": _display(res, calc.norm_unit(tu)), "unit": calc.norm_unit(tu),
               "used_ingredient_density": bool(ing and calc.unit_dim(fu) != calc.unit_dim(tu))})


@bp.post("/people")
@login_required
def people():
    """Portion Intelligence: translate a guest list into 'adult-equivalent' servings with an event buffer."""
    d = get_json()
    adults = v_num(d, "adults", minimum=0, maximum=5000, default=0)
    teens = v_num(d, "teens", minimum=0, maximum=5000, default=0)
    kids = v_num(d, "children", minimum=0, maximum=5000, default=0)
    seniors = v_num(d, "seniors", minimum=0, maximum=5000, default=0)
    appetite = v_choice(d, "appetite", ["light", "normal", "hearty"], default="normal")
    event = v_choice(d, "event", ["family_meal", "party", "buffet", "wedding"], default="family_meal")
    if adults + teens + kids + seniors <= 0:
        raise ApiError(400, "Enter at least one guest.")
    eq = adults + teens * 0.85 + kids * 0.55 + seniors * 0.8
    eq *= {"light": 0.85, "normal": 1.0, "hearty": 1.2}[appetite]
    buffer = {"family_meal": 0, "party": 10, "buffet": 15, "wedding": 15}[event]
    heads = adults + teens + kids + seniors
    servings = math.ceil(eq * (1 + buffer / 100.0))
    return ok({"guests": heads, "adult_equivalents": round(eq, 1), "buffer_percent": buffer, "recommended_servings": servings,
               "tip": "Large gatherings usually need about 10-15% extra for second helpings and spillage." if buffer else
               "Family meals rarely need a buffer; cook extra only if you want leftovers."})
