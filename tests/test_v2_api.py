"""Integration tests for the 2.0 endpoints (need the same test database as test_api.py)."""
import uuid
from datetime import date, timedelta
from tests.conftest import Client


def _other(app):
    c = Client(app)
    st, body = c.post("/api/auth/register", {"name": "Other Cook", "email": f"o{uuid.uuid4().hex[:10]}@example.com", "password": "Passw0rdTest"})
    assert st == 201, body
    return c


def test_family_crud_and_privacy(app, user):
    st, b = user.post("/api/family", {"name": "Amma", "diet": "vegetarian", "allergies": "Peanut, milk", "dislikes": ["brinjal"], "favourites": "dosa"})
    assert st == 201 and b["data"]["allergies"] == ["peanut", "milk"] and b["data"]["diet"] == "vegetarian"
    mid = b["data"]["id"]
    assert user.post("/api/family", {"name": "X", "diet": "keto"})[0] == 400
    assert user.put(f"/api/family/{mid}", {"name": "Amma K", "diet": "vegan"})[1]["data"]["name"] == "Amma K"
    other = _other(app)
    assert other.get("/api/family")[1]["data"] == []
    assert other.put(f"/api/family/{mid}", {"name": "hack"})[0] == 404
    assert other.delete(f"/api/family/{mid}")[0] == 404
    st, rec = user.get("/api/family/recommendations")
    assert st == 200 and "combined" in rec["data"] and rec["data"]["members"][0]["name"] == "Amma K"
    assert user.delete(f"/api/family/{mid}")[0] == 200


def test_family_recommendations_need_a_member(user):
    assert user.get("/api/family/recommendations")[0] == 400


def test_regional_lists_catalogue_regions(user):
    st, b = user.get("/api/regional")
    assert st == 200 and isinstance(b["data"], list)


def test_receipt_updates_pantry_and_report(app, user):
    body = {"store": "Test Mart", "purchased_on": date.today().isoformat(), "add_to_pantry": True,
            "items": [{"name": "basmati rice", "quantity": 1, "unit": "kg", "price": 120}, {"name": "onion", "quantity": 2, "unit": "kg", "price": 80}]}
    st, b = user.post("/api/receipts", body)
    assert st == 201 and b["data"]["total"] == 200 and b["data"]["pantry"]["added"] == 2
    user.post("/api/receipts", {**body, "items": [body["items"][0]]})            # same rice again -> merged, not duplicated
    pantry = user.get("/api/pantry")[1]["data"]
    rice = [i for i in pantry if i["name"] == "basmati rice"]
    assert len(rice) == 1 and float(rice[0]["quantity"]) == 2
    rep = user.get("/api/receipts/report")[1]["data"]
    assert rep["this_month"] == 320 and len(rep["months"]) == 6
    assert _other(app).get("/api/receipts")[1]["data"] == []
    assert user.post("/api/receipts", {"items": []})[0] == 400
    assert user.post("/api/receipts", {**body, "purchased_on": (date.today() + timedelta(days=30)).isoformat()})[0] == 400


def test_waste_log_from_pantry_and_dashboard(user):
    soon = (date.today() + timedelta(days=2)).isoformat()
    pid = user.post("/api/pantry", {"name": "spinach", "quantity": 1, "unit": "kg", "expiry_date": soon})[1]["data"]["id"]
    st, b = user.post("/api/waste", {"pantry_id": pid, "outcome": "used"})
    assert st == 201 and b["data"]["outcome"] == "rescued"
    assert all(i["id"] != pid for i in user.get("/api/pantry")[1]["data"])
    assert user.post("/api/waste", {"name": "old curd", "quantity": 1, "unit": "piece", "outcome": "wasted"})[0] == 201
    d = user.get("/api/waste/dashboard")[1]["data"]
    assert d["this_month"]["rescued"]["count"] == 1 and d["this_month"]["wasted"]["count"] == 1
    assert user.post("/api/waste", {"pantry_id": 99999999, "outcome": "used"})[0] == 404
    assert user.post("/api/waste", {"name": "x", "quantity": 1, "outcome": "bad"})[0] == 400


def test_scanners_refuse_politely_without_ai(user):
    for url in ("/api/scan/fridge", "/api/scan/receipt"):
        st, b = user.post(url, {"image": "data:image/png;base64,AAAA"})
        assert st == 503 and b.get("needs_ai") is True
    assert user.post("/api/import/preview", {"url": "http://127.0.0.1/x"})[0] == 422
