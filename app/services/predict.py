"""Smart Pantry prediction: estimates how fast an ingredient is used and when it will run out.

The estimate comes only from the user's own history (quantity reductions and 'used' removals recorded in
pantry_events). With too little history it says so instead of guessing."""
from datetime import date, timedelta
from .. import db

WINDOW_DAYS = 60
MIN_USES = 2
MIN_OBSERVED_DAYS = 3
RESTOCK_DAYS = 7


def record_use(uid, name, unit, amount):
    """Remember that `amount` of an item was used. Never raises - tracking must not break the main action."""
    try:
        if amount and float(amount) > 0:
            db.execute("INSERT INTO pantry_events (user_id, name, unit, delta) VALUES (%s,%s,%s,%s)", (uid, name, unit, -float(amount)))
    except Exception:
        db.rollback()


def predict(uses, qty, today=None):
    """uses: [(date, amount_used > 0)] for ONE item and unit. Returns None when there isn't enough history."""
    today = today or date.today()
    recent = sorted((d, a) for d, a in uses if a > 0 and 0 <= (today - d).days <= WINDOW_DAYS)
    if len(recent) < MIN_USES:
        return None
    observed = (today - recent[0][0]).days + 1
    if observed < MIN_OBSERVED_DAYS:
        return None
    daily = sum(a for _, a in recent) / observed
    if daily <= 0:
        return None
    days_left = float(qty) / daily
    return {"daily_use": round(daily, 3), "days_left": round(days_left, 1),
            "runs_out_on": (today + timedelta(days=int(days_left))).isoformat() if days_left < 3650 else None,
            "uses_logged": len(recent), "confidence": "low" if len(recent) < 3 else "medium" if len(recent) < 6 else "high",
            "restock": days_left <= RESTOCK_DAYS, "suggested_buy": round(max(0.0, daily * 14 - float(qty)), 2)}


def predictions_for(uid, today=None):
    today = today or date.today()
    start = today - timedelta(days=WINDOW_DAYS)
    items = db.query("SELECT id, name, unit, quantity FROM pantry_items WHERE user_id=%s AND quantity>0", (uid,))
    ev = {}
    for r in db.query("SELECT name, unit, delta, created_at FROM pantry_events WHERE user_id=%s AND created_at>=%s AND delta<0", (uid, start)):
        ev.setdefault((r["name"], r["unit"]), []).append((r["created_at"].date() if hasattr(r["created_at"], "date") else date.fromisoformat(str(r["created_at"])[:10]), -float(r["delta"])))
    out = []
    for it in items:
        p = predict(ev.get((it["name"], it["unit"]), []), it["quantity"], today)
        if p:
            out.append({"name": it["name"], "unit": it["unit"], "quantity": float(it["quantity"]), **p})
    return sorted(out, key=lambda x: x["days_left"])
