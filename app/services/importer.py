"""Recipe Importer: pulls a recipe from a web page that publishes schema.org/Recipe structured data (JSON-LD).

Most recipe sites do. Pages without structured data (and video links such as YouTube) are NOT supported and
produce a clear error - nothing is guessed."""
import html as html_lib
import ipaddress
import json
import re
import socket
from urllib.parse import urlparse, urljoin
import requests
from . import calc

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 10
VIDEO_HOSTS = ("youtube.com", "youtu.be", "instagram.com", "tiktok.com", "facebook.com", "fb.watch")


class ImportError_(Exception):
    """User-facing import failure."""


def _is_public_ip(ip):
    a = ipaddress.ip_address(ip)
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified)


def check_url(url):
    """Validate scheme/host and refuse internal addresses (SSRF guard). Returns the parsed URL."""
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ImportError_("Please paste a full web address starting with http:// or https://")
    host = u.hostname.lower()
    if any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS):
        raise ImportError_("Video and social links can't be imported - there is no recipe text to read. Paste the recipe web page instead.")
    try:
        infos = socket.getaddrinfo(host, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ImportError_("That website address could not be found.")
    if not infos or not all(_is_public_ip(i[4][0]) for i in infos):
        raise ImportError_("That address is not allowed.")
    return u


def fetch_html(url):
    cur = url
    for _ in range(4):
        check_url(cur)
        try:
            r = requests.get(cur, timeout=TIMEOUT, stream=True, allow_redirects=False,
                             headers={"User-Agent": "Mozilla/5.0 (compatible; RecipeWiseImporter/1.0)", "Accept": "text/html,application/xhtml+xml"})
        except requests.RequestException:
            raise ImportError_("The website could not be reached.")
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
            cur = urljoin(cur, r.headers["Location"])
            r.close()
            continue
        if r.status_code != 200:
            r.close()
            raise ImportError_(f"The website answered with an error ({r.status_code}).")
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype.lower() and "xml" not in ctype.lower():
            r.close()
            raise ImportError_("That link is not a web page.")
        body = b""
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) > MAX_BYTES:
                break
        r.close()
        return body[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
    raise ImportError_("Too many redirects.")


# ------------------------------------------------------------------ parsing
def _walk(node):
    if isinstance(node, list):
        for x in node:
            yield from _walk(x)
    elif isinstance(node, dict):
        yield node
        for k in ("@graph", "mainEntity", "itemListElement"):
            if k in node:
                yield from _walk(node[k])


def _is_recipe(n):
    t = n.get("@type")
    return (t == "Recipe") or (isinstance(t, list) and "Recipe" in t)


def find_recipe_node(page_html):
    for m in re.finditer(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", page_html, re.S | re.I):
        raw = html_lib.unescape(m.group(1)).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for n in _walk(data):
            if _is_recipe(n):
                return n
    return None


def _text(v):
    if isinstance(v, list):
        v = v[0] if v else ""
    if isinstance(v, dict):
        v = v.get("name") or v.get("text") or ""
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", str(v or "")))).strip()


def parse_duration(v):
    """ISO-8601 duration (PT1H30M) -> minutes."""
    m = re.fullmatch(r"P(?:T)?(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?", str(v or "").strip(), re.I)
    if not m:
        return 0
    d, h, mi = (int(x or 0) for x in m.groups())
    return d * 1440 + h * 60 + mi


def _steps(v):
    out = []
    if isinstance(v, str):
        parts = [p for p in re.split(r"\r?\n+", _text_keep_lines(v)) if p.strip()]
        return [_text(p) for p in parts] if len(parts) > 1 else [_text(v)]
    for x in v or []:
        if isinstance(x, str):
            out.append(_text(x))
        elif isinstance(x, dict):
            if x.get("itemListElement"):
                out.extend(_steps(x["itemListElement"]))
            elif x.get("text") or x.get("name"):
                out.append(_text(x.get("text") or x.get("name")))
    return [s for s in out if s]


def _text_keep_lines(s):
    return html_lib.unescape(re.sub(r"<br\s*/?>|</p>|</li>", "\n", str(s), flags=re.I))


_UNIT_RX = (r"(?:tsp|tbsp|teaspoons?|tablespoons?|cups?|ml|l|litres?|liters?|g|gm|grams?|kg|kilograms?|oz|ounces?|lb|lbs|pounds?|"
            r"pinch(?:es)?|cloves?|pieces?|pcs?|slices?|sprigs?|bunch(?:es)?|cans?)")
_QTY_RX = r"(\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?(?:\s*[½⅓⅔¼¾⅛])?|[½⅓⅔¼¾⅛])"


def parse_ingredient(line):
    """'2 1/2 cups basmati rice, soaked' -> {'name','quantity','unit','note'}. Unparseable quantity -> 1 piece."""
    s = _text(line)
    note = ""
    if "," in s:
        s, note = s.split(",", 1)
        note = note.strip()[:120]
    m = re.match(rf"^{_QTY_RX}\s*({_UNIT_RX})?\.?\s+(?:of\s+)?(.+)$", s.strip(), re.I)
    if m:
        try:
            q = calc.parse_quantity(m.group(1).replace(",", "."))
        except (ValueError, TypeError, ZeroDivisionError):
            q = 1.0
        unit = calc.norm_unit(m.group(2) or "")
        name = m.group(3)
    else:
        q, unit, name = 1.0, "piece", s
    name = re.sub(r"\(.*?\)", "", name).strip(" -–.")[:120]
    if unit not in calc.VOL_ML and unit not in calc.WT_G:
        unit = "piece"
    return {"name": name, "quantity": round(q, 3) if q > 0 else 1.0, "unit": unit, "note": note}


def _servings(v):
    m = re.search(r"\d+", _text(v))
    return max(1, min(100, int(m.group()))) if m else 2


def _diet(node):
    suit = json.dumps(node.get("suitableForDiet", "")).lower()
    return "vegan" if "vegan" in suit else "vegetarian" if "vegetarian" in suit else "vegetarian"


def recipe_from_node(n, source_url=""):
    name = _text(n.get("name"))
    ings = [parse_ingredient(x) for x in (n.get("recipeIngredient") or n.get("ingredients") or []) if _text(x)]
    ings = [i for i in ings if i["name"]]
    steps = _steps(n.get("recipeInstructions"))
    if not name or not ings or not steps:
        raise ImportError_("A recipe was found, but it has no ingredients or steps to import.")
    prep, cook, total = (parse_duration(n.get(k)) for k in ("prepTime", "cookTime", "totalTime"))
    if not prep and not cook and total:
        cook = total
    img = n.get("image")
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url", "")
    nut = n.get("nutrition") if isinstance(n.get("nutrition"), dict) else {}

    def nnum(k):
        m = re.search(r"\d+(?:\.\d+)?", str(nut.get(k) or ""))
        return float(m.group()) if m else 0.0
    nutrition = {"calories": nnum("calories"), "protein": nnum("proteinContent"), "carbs": nnum("carbohydrateContent"),
                 "fat": nnum("fatContent"), "fiber": nnum("fiberContent")}
    host = urlparse(source_url).hostname or ""
    return {"name": name[:160], "description": _text(n.get("description"))[:600],
            "cuisine": (_text(n.get("recipeCuisine")) or "Indian")[:40], "meal_type": "Lunch", "diet_type": _diet(n),
            "prep_time": prep, "cook_time": cook, "base_servings": _servings(n.get("recipeYield")),
            "ingredients": ings[:60], "steps": [s[:1000] for s in steps[:60]], "image_url": str(img or "")[:500] if str(img or "").startswith("http") else "",
            "tips": (f"Imported from {host}" if host else "")[:600], "nutrition": nutrition if any(nutrition.values()) else None,
            "source_url": source_url}


def parse_recipe_html(page_html, source_url=""):
    node = find_recipe_node(page_html)
    if not node:
        raise ImportError_("No structured recipe data was found on that page, so it can't be imported automatically. "
                           "Pages that publish recipe data work best; otherwise add the recipe manually.")
    return recipe_from_node(node, source_url)


def import_url(url):
    check_url(url)
    return parse_recipe_html(fetch_html(url), url)
