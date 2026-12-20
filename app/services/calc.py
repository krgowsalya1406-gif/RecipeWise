"""Unit conversion, fractions, nutrition / cost estimation, difficulty analysis, ingredient matching."""
import re
from fractions import Fraction
from .. import db

VOL_ML = {"ml": 1.0, "l": 1000.0, "tsp": 4.92892, "tbsp": 14.7868, "cup": 236.588, "fl_oz": 29.5735,
          "pinch": 0.3, "dash": 0.6}
WT_G = {"g": 1.0, "kg": 1000.0, "oz": 28.3495, "lb": 453.592, "mg": 0.001}
ALIASES = {
    "teaspoon": "tsp", "teaspoons": "tsp", "tsps": "tsp", "tablespoon": "tbsp", "tablespoons": "tbsp", "tbsps": "tbsp",
    "cups": "cup", "gram": "g", "grams": "g", "gm": "g", "gms": "g", "kilogram": "kg", "kilograms": "kg", "kgs": "kg",
    "litre": "l", "liter": "l", "litres": "l", "liters": "l", "lt": "l", "millilitre": "ml", "milliliter": "ml",
    "millilitres": "ml", "milliliters": "ml", "mls": "ml", "ounce": "oz", "ounces": "oz", "pound": "lb", "pounds": "lb",
    "lbs": "lb", "fl oz": "fl_oz", "floz": "fl_oz", "pinches": "pinch", "dashes": "dash",
    "pieces": "piece", "pc": "piece", "pcs": "piece", "nos": "piece", "no": "piece", "whole": "piece", "clove": "piece",
    "cloves": "piece", "slice": "piece", "slices": "piece", "sprig": "piece", "sprigs": "piece", "bunch": "piece",
    "leaf": "piece", "leaves": "piece", "stalk": "piece", "can": "piece", "": "piece", "unit": "piece", "units": "piece",
}
UNICODE_FRACTIONS = {"½": " 1/2", "⅓": " 1/3", "⅔": " 2/3", "¼": " 1/4", "¾": " 3/4", "⅛": " 1/8", "⅜": " 3/8",
                     "⅝": " 5/8", "⅞": " 7/8", "⅕": " 1/5"}


def norm_unit(u):
    u = (u or "").strip().lower().replace(".", "")
    u = ALIASES.get(u, u)
    return u


def unit_dim(u):
    u = norm_unit(u)
    if u in VOL_ML:
        return "vol"
    if u in WT_G:
        return "wt"
    return "count"


def parse_quantity(v):
    """Accepts 2, 1.5, '1/2', '1 1/2', '1-1/2', '½', '1½'. Returns float or raises ValueError."""
    if isinstance(v, bool):
        raise ValueError("bad quantity")
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    for k, rep in UNICODE_FRACTIONS.items():
        s = s.replace(k, rep)
    s = s.strip().replace(",", ".") if re.fullmatch(r"\d+,\d+", s.strip()) else s.strip()
    s = re.sub(r"(\d)-(\d+/\d+)", r"\1 \2", s)
    if not s:
        raise ValueError("empty")
    total = Fraction(0)
    parts = s.split()
    if len(parts) > 2:
        raise ValueError("bad quantity")
    for p in parts:
        if "/" in p:
            n, d = p.split("/")
            if int(d) == 0:
                raise ValueError("zero denominator")
            total += Fraction(int(n), int(d))
        else:
            total += Fraction(p)
    return float(total)


_FRACS = [(1, 2), (1, 3), (2, 3), (1, 4), (3, 4), (1, 8), (3, 8), (5, 8), (7, 8)]
_FRAC_CHARS = {(1, 2): "½", (1, 3): "⅓", (2, 3): "⅔", (1, 4): "¼", (3, 4): "¾", (1, 8): "⅛", (3, 8): "⅜", (5, 8): "⅝", (7, 8): "⅞"}


def fmt_fraction(x):
    """Pretty fractional display: 1.5 -> '1 ½', 0.33 -> '⅓'. Falls back to decimals."""
    if x is None:
        return ""
    if x < 0.0625:
        return "a pinch" if x > 0 else "0"
    whole = int(x)
    frac = x - whole
    if frac < 0.03:
        return str(whole)
    if frac > 0.97:
        return str(whole + 1)
    best, err = None, 0.03
    for n, d in _FRACS:
        e = abs(frac - n / d)
        if e < err:
            best, err = (n, d), e
    if best:
        ch = _FRAC_CHARS[best]
        return f"{whole} {ch}" if whole else ch
    return f"{x:.2f}".rstrip("0").rstrip(".")


def fmt_num(x, digits=1):
    if x is None:
        return ""
    s = f"{x:.{digits}f}".rstrip("0").rstrip(".")
    return s or "0"


def convert_amount(ing, qty, unit):
    """Return dict(g, ml, pc) for a quantity of a given ingredient row."""
    u = norm_unit(unit)
    d = float(ing.get("density") or 1) or 1.0
    gpp = float(ing.get("grams_per_piece") or 50) or 50.0
    dim = unit_dim(u)
    if dim == "wt":
        g = qty * WT_G[u]
    elif dim == "vol":
        g = qty * VOL_ML[u] * d
    else:
        g = qty * gpp
    return {"g": g, "ml": g / d, "pc": g / gpp}


def convert_units(value, from_unit, to_unit, ing=None):
    """Convert between units. Same dimension is exact; cross-dimension needs an ingredient (density)."""
    f, t = norm_unit(from_unit), norm_unit(to_unit)
    df, dt = unit_dim(f), unit_dim(t)
    if df == "count" or dt == "count":
        if f == t:
            return value
        if ing is None:
            raise ValueError("Converting to or from pieces needs a known ingredient.")
    if df == dt == "vol":
        return value * VOL_ML[f] / VOL_ML[t]
    if df == dt == "wt":
        return value * WT_G[f] / WT_G[t]
    if ing is None:
        raise ValueError("Converting between weight and volume needs a known ingredient (density).")
    amt = convert_amount(ing, value, f)
    if dt == "wt":
        return amt["g"] / WT_G[t]
    if dt == "vol":
        return amt["ml"] / VOL_ML[t]
    return amt["pc"]


def canonical(ing, qty, unit):
    """Quantity in the ingredient's pricing unit: ('g'|'ml'|'piece', value)."""
    a = convert_amount(ing, qty, unit)
    pu = ing.get("price_unit") or "kg"
    if pu == "kg":
        return "g", a["g"]
    if pu == "l":
        return "ml", a["ml"]
    return "piece", a["pc"]


def fmt_canonical(unit, value):
    if unit == "g" and value >= 1000:
        return round(value / 1000, 2), "kg"
    if unit == "ml" and value >= 1000:
        return round(value / 1000, 2), "l"
    if unit == "piece":
        return float(-(-value // 1)) if value % 1 > 0.1 else float(round(value)), "piece"
    return round(value, 1), unit


def price_of(ing, qty, unit):
    cu, v = canonical(ing, qty, unit)
    p = float(ing.get("price") or 0)
    if cu in ("g", "ml"):
        return p * v / 1000.0
    return p * v


def nutrition_of(ing, qty, unit):
    g = convert_amount(ing, qty, unit)["g"]
    f = g / 100.0
    return {"calories": float(ing["kcal"]) * f, "protein": float(ing["protein"]) * f,
            "carbs": float(ing["carbs"]) * f, "fat": float(ing["fat"]) * f}


# ---- ingredient table helpers ---------------------------------------------
KEYWORD_CATEGORY = [
    ("Vegetables", "onion tomato potato carrot spinach cauliflower pea capsicum pepper cabbage brinjal eggplant cucumber garlic ginger chilli coriander mushroom broccoli beans corn lettuce okra bhindi gourd pumpkin palak methi"),
    ("Fruits", "apple banana mango orange lemon lime grape berry strawberry papaya pineapple avocado pomegranate melon"),
    ("Grains & Cereals", "rice flour atta maida oats poha pasta noodle bread semolina rava quinoa wheat millet ragi cornflour"),
    ("Pulses & Legumes", "dal lentil chickpea chana rajma bean soya tofu moong toor urad masoor"),
    ("Dairy & Eggs", "milk curd yogurt yoghurt paneer butter ghee cheese cream egg"),
    ("Meat & Seafood", "chicken mutton lamb fish prawn shrimp beef pork crab"),
    ("Spices & Herbs", "turmeric cumin masala powder pepper cardamom cinnamon clove bay leaf mustard seed salt oregano basil hing asafoetida"),
    ("Oils & Condiments", "oil sauce vinegar ketchup honey sugar jaggery tamarind mayonnaise paste puree"),
    ("Nuts & Dry Fruits", "almond cashew walnut raisin peanut pistachio date"),
]


def guess_category(name):
    n = (name or "").lower()
    for cat, words in KEYWORD_CATEGORY:
        if any(re.search(r"\b" + re.escape(w), n) for w in words.split()):
            return cat
    return "Other"


def norm_name(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def find_ingredient(name):
    name = norm_name(name)
    if not name:
        return None
    row = db.query("SELECT * FROM ingredients WHERE name=%s", (name,), one=True)
    if row:
        return row
    # simple singular/plural tolerance
    alt = name[:-1] if name.endswith("s") else name + "s"
    return db.query("SELECT * FROM ingredients WHERE name=%s", (alt,), one=True)


def get_or_create_ingredient(name):
    name = norm_name(name)[:120]
    row = find_ingredient(name)
    if row:
        return row
    db.execute("INSERT INTO ingredients (name, category, price_unit) VALUES (%s,%s,'kg') "
               "ON DUPLICATE KEY UPDATE name=name", (name, guess_category(name)))
    return db.query("SELECT * FROM ingredients WHERE name=%s", (name,), one=True)


def estimate_recipe(ings, servings):
    """ings: [{'name','quantity','unit'}]. Returns (nutrition_per_serving, cost_per_serving).
    Ingredients unknown to the table contribute nothing - values are approximations."""
    tot = {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    cost = 0.0
    servings = max(float(servings or 1), 1)
    for it in ings:
        row = find_ingredient(it["name"])
        if not row:
            continue
        n = nutrition_of(row, float(it["quantity"]), it["unit"])
        for k in tot:
            tot[k] += n[k]
        cost += price_of(row, float(it["quantity"]), it["unit"])
    per = {k: round(v / servings, 1) for k, v in tot.items()}
    return per, round(cost / servings, 2)


def analyze_difficulty(steps, total_time, n_ingredients):
    """Transparent scoring: more steps, more time and more ingredients = harder."""
    n_steps = len(steps)
    pts_steps = min(n_steps, 10) / 10 * 40
    pts_time = min(total_time, 120) / 120 * 35
    pts_ing = min(n_ingredients, 20) / 20 * 25
    score = round(pts_steps + pts_time + pts_ing)
    level = "Easy" if score < 38 else "Medium" if score < 62 else "Hard"
    return {"level": level, "score": score,
            "factors": {"steps": n_steps, "total_time_min": total_time, "ingredients": n_ingredients}}


# ---- matching pantry / fridge items to recipe ingredients ------------------
# Basics assumed to be in every kitchen when matching recipes to what the user has
STAPLES = {"salt", "water", "ice", "vegetable oil", "olive oil", "sugar", "turmeric powder", "red chilli powder", "coriander powder",
           "cumin seeds", "mustard seeds", "garam masala", "black pepper"}


def _tokens(s):
    toks = re.findall(r"[a-z]+", norm_name(s))
    out = set()
    for t in toks:
        if t.endswith("ies") and len(t) > 4:
            t = t[:-3] + "y"
        elif t.endswith("oes"):
            t = t[:-2]
        elif t.endswith("s") and not t.endswith("ss") and len(t) > 3:
            t = t[:-1]
        out.add(t)
    return out - {"fresh", "chopped", "sliced", "ripe", "raw", "dry", "dried", "whole", "boiled", "cooked", "leftover"}


def names_match(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    return ta <= tb or tb <= ta


def match_score(have_names, recipe_ing_names):
    """Returns (matched_names, missing_names) for a recipe against a list of available item names."""
    matched, missing = [], []
    for ing in recipe_ing_names:
        if norm_name(ing) in STAPLES or any(names_match(h, ing) for h in have_names):
            matched.append(ing)
        else:
            missing.append(ing)
    return matched, missing
