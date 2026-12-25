"""Import a recipe from a public web page that publishes schema.org Recipe data (JSON-LD)."""
import html
import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlparse

import requests

from ..utils import ApiError
from . import calc

MAX_BYTES = 3 * 1024 * 1024
UNIT_WORDS = {
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "kg": "kg", "ml": "ml", "l": "l", "litre": "l", "litres": "l",
    "liter": "l", "liters": "l", "tsp": "tsp", "teaspoon": "tsp", "teaspoons": "tsp", "tbsp": "tbsp", "tablespoon": "tbsp",
    "tablespoons": "tbsp", "cup": "cup", "cups": "cup", "pinch": "pinch", "oz": "oz", "ounce": "oz", "ounces": "oz",
    "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb",
}
_NUM = r"(?:\d+\s+\d+/\d+|\d+\s*[½⅓⅔¼¾⅛⅜⅝⅞]|\d+/\d+|\d+(?:\.\d+)?|[½⅓⅔¼¾⅛⅜⅝⅞])"


def _public(ip):
    a = ipaddress.ip_address(ip.split("%")[0])
    return a.is_global and not a.is_multicast


def _check_url(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.port not in (None, 80, 443):
        raise ApiError(400, "Enter a normal web link starting with https://")
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except (socket.gaierror, UnicodeError):
        raise ApiError(400, "That website could not be found.")
    if not all(_public(i[4][0]) for i in infos):
        raise ApiError(400, "That link is not a public website.")


def fetch_page(url):
    """Download a page, refusing private network addresses on every redirect hop."""
    s = requests.Session()
    s.trust_env = False
    try:
        for _ in range(4):
            _check_url(url)
            with s.get(url, timeout=10, stream=True, allow_redirects=False,
                       headers={"User-Agent": "RecipeWise/1.0 (recipe import)", "Accept": "text/html"}) as r:
                # the address actually connected to must also be public (guards against DNS switching)
                sock = getattr(getattr(r.raw, "connection", None) or getattr(r.raw, "_connection", None), "sock", None)
                if sock is not None and not _public(sock.getpeername()[0]):
                    raise ApiError(400, "That link is not a public website.")
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("Location", ""))
                    continue
                if r.status_code != 200:
                    raise ApiError(400, f"That website refused the request (status {r.status_code}).")
                body = b""
                for chunk in r.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ApiError(400, "That page is too large to import.")
                enc = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else "utf-8"
                return body.decode(enc, errors="replace")
    except (requests.RequestException, LookupError):
        raise ApiError(400, "Could not open that link.")
    raise ApiError(400, "That link redirects too many times.")


def _find_recipe(node):
    if isinstance(node, list):
        for x in node:
            found = _find_recipe(x)
            if found:
                return found
    elif isinstance(node, dict):
        t = node.get("@type")
        if t == "Recipe" or (isinstance(t, list) and "Recipe" in t):
            return node
        return _find_recipe(node.get("@graph"))
    return None


def _text(v, limit):
    if isinstance(v, list):
        v = v[0] if v else ""
    if not isinstance(v, (str, int, float)):
        return ""
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(str(v))).split())[:limit]


def parse_ingredient(line):
    line = _text(line, 200)
    m = re.match(rf"^({_NUM})(?:\s*(?:-|–|to)\s*{_NUM})?\s*(.*)$", line)
    qty, rest = 1.0, line
    if m:
        raw = re.sub(r"(\d)\s*([½⅓⅔¼¾⅛⅜⅝⅞])", r"\1\2", m.group(1))
        try:
            qty, rest = calc.parse_quantity(raw), m.group(2)
        except (ValueError, ZeroDivisionError):
            pass
    unit = "piece"
    w = re.match(r"^([A-Za-z]+)\.?\s+(.*)$", rest)
    if w and w.group(1).lower() in UNIT_WORDS:
        unit, rest = UNIT_WORDS[w.group(1).lower()], w.group(2)
    name = re.sub(r"\([^)]*\)", "", rest)
    name = re.sub(r"^of\s+", "", name.split(",")[0].strip(), flags=re.I)[:120]
    return {"name": name or line[:120], "quantity": round(qty, 3) if 0 < qty <= 100000 else 1, "unit": unit}


def _steps(v):
    if isinstance(v, str):
        return [s for s in (_text(x, 1000) for x in re.split(r"\n|</p>|</li>|<br\s*/?>", v)) if s]
    if isinstance(v, list):
        return [s for x in v for s in _steps(x)]
    if isinstance(v, dict):
        return _steps(v["itemListElement"]) if v.get("itemListElement") else _steps(str(v.get("text") or v.get("name") or ""))
    return []


def _minutes(v):
    m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?", str(v or ""))
    if not m:
        return 0
    d, h, mi = (int(x or 0) for x in m.groups())
    return min(d * 1440 + h * 60 + mi, 1440)


def extract_recipe(page):
    """Return a prefill dict for the recipe form, or None if the page has no recipe data."""
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            r = _find_recipe(json.loads(block.strip(), strict=False))
        except (ValueError, RecursionError):
            continue
        if not r:
            continue
        ings = [parse_ingredient(x) for x in (r.get("recipeIngredient") or [])[:60] if _text(x, 200)]
        steps = _steps(r.get("recipeInstructions"))[:60]
        if not ings or not steps:
            continue
        prep, cook = _minutes(r.get("prepTime")), _minutes(r.get("cookTime"))
        if not prep + cook:
            cook = _minutes(r.get("totalTime")) or 20
        serv = re.search(r"\d+", _text(r.get("recipeYield"), 40))
        return {"name": _text(r.get("name"), 160), "description": _text(r.get("description"), 600),
                "cuisine": _text(r.get("recipeCuisine"), 40) or "Indian", "prep_time": prep, "cook_time": cook,
                "base_servings": max(1, min(int(serv.group()), 100)) if serv else 2, "ingredients": ings, "steps": steps}
    return None
