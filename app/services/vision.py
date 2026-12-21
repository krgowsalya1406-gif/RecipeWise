"""Image understanding for the Fridge Scanner and Receipt Scanner.

Everything here is produced by the configured vision-capable AI model. When no AI key is configured the
functions raise AIError and the routes return a clear error - they never return made-up detections."""
import base64
import binascii
import re
from . import ai, calc
from .ai import AIError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
UNITS_TXT = "g, kg, ml, l, piece"

FRIDGE_SYSTEM = ("You are a careful kitchen assistant that looks at a photo of a fridge, pantry shelf or groceries and lists the food "
                 "items you can actually SEE. Never guess items that are not visible. Be conservative with quantities.")
FRIDGE_PROMPT = ('List every distinct food or drink item visible in this photo. Return JSON: {"items": [{"name": str (singular, plain, '
                 'e.g. "tomato"), "quantity": number (best estimate), "unit": one of [' + UNITS_TXT + '], "confidence": "high"|"medium"|"low", '
                 '"perishable": boolean, "shelf_days": integer or null (typical days it stays good once opened/purchased, only an estimate)}], '
                 '"notes": str}. If the photo shows no food, return {"items": [], "notes": "why"}.')

RECEIPT_SYSTEM = ("You are an accurate OCR engine for grocery receipts. Copy item names, quantities and prices exactly as printed. "
                  "Do not invent items. If a value is unreadable, use null.")
RECEIPT_PROMPT = ('Read this grocery receipt. Return JSON: {"store": str or null, "date": "YYYY-MM-DD" or null, "currency": str or null, '
                  '"items": [{"name": str (cleaned product name), "quantity": number, "unit": one of [' + UNITS_TXT + '], '
                  '"price": number (line total as printed)}], "total": number or null}. Skip tax, discount and payment lines.')


def decode_data_url(data_url):
    """'data:image/jpeg;base64,xxxx' -> (media_type, base64 string). Raises ValueError on bad input."""
    if not isinstance(data_url, str):
        raise ValueError("Send the photo as an image.")
    m = re.match(r"^data:(image/[a-z+.-]+);base64,([A-Za-z0-9+/=\s]+)$", data_url.strip(), re.I)
    if not m:
        raise ValueError("The photo could not be read. Please upload a JPG, PNG or WebP image.")
    media = m.group(1).lower()
    if media == "image/jpg":
        media = "image/jpeg"
    if media not in ai.ALLOWED_IMAGE_TYPES:
        raise ValueError("Unsupported image type. Please upload a JPG, PNG or WebP image.")
    b64 = re.sub(r"\s+", "", m.group(2))
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The photo data is corrupted. Please try again.")
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("That photo is too large (max 5 MB).")
    if len(raw) < 200:
        raise ValueError("That photo looks empty.")
    return media, b64


def _num(v, default=None):
    try:
        f = float(v)
        return f if f == f and f >= 0 and f < 1e7 else default
    except (TypeError, ValueError):
        return default


def _unit(u):
    u = calc.norm_unit(u)
    return u if (u in calc.VOL_ML or u in calc.WT_G or u == "piece") else "piece"


def clean_items(raw, with_price=False):
    out = []
    for it in (raw or [])[:80]:
        if not isinstance(it, dict):
            continue
        name = calc.norm_name(str(it.get("name") or "").strip())[:120]
        if not name:
            continue
        q = _num(it.get("quantity"), 1.0) or 1.0
        row = {"name": name, "quantity": round(q, 2), "unit": _unit(it.get("unit"))}
        if with_price:
            row["price"] = round(_num(it.get("price"), 0.0) or 0.0, 2)
        else:
            row["confidence"] = it.get("confidence") if it.get("confidence") in ("high", "medium", "low") else "medium"
            row["perishable"] = bool(it.get("perishable"))
            sd = _num(it.get("shelf_days"))
            row["shelf_days"] = int(sd) if sd is not None and 0 < sd <= 365 else None
        ing = calc.find_ingredient(name)
        row["category"] = ing["category"] if ing else calc.guess_category(name)
        out.append(row)
    return out


def scan_fridge(media, b64):
    obj = ai.extract_json(ai.complete_vision(FRIDGE_SYSTEM, FRIDGE_PROMPT, b64, media, 2000))
    if not isinstance(obj, dict):
        raise AIError("The AI returned an unusable answer.")
    return {"items": clean_items(obj.get("items")), "notes": str(obj.get("notes") or "")[:300]}


def scan_receipt(media, b64):
    obj = ai.extract_json(ai.complete_vision(RECEIPT_SYSTEM, RECEIPT_PROMPT, b64, media, 2500))
    if not isinstance(obj, dict):
        raise AIError("The AI returned an unusable answer.")
    date = str(obj.get("date") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = ""
    items = clean_items(obj.get("items"), with_price=True)
    return {"store": str(obj.get("store") or "")[:120], "date": date, "items": items,
            "total": _num(obj.get("total")) if obj.get("total") is not None else round(sum(i["price"] for i in items), 2)}
