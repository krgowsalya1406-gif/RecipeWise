import json
import uuid
from datetime import date, timedelta
import pytest
from app import db
from app.services import calc, ai, ai_features


# ------------------------------------------------------------------ auth
def test_register_login_logout_session(app, client):
    email = f"a{uuid.uuid4().hex[:8]}@example.com"
    assert client.get("/api/auth/me")[1]["authenticated"] is False
    st, b = client.post("/api/auth/register", {"name": "Asha", "email": email, "password": "Secret123"})
    assert st == 201 and b["data"]["email"] == email
    assert "password_hash" not in json.dumps(b)
    assert client.get("/api/auth/me")[1]["authenticated"] is True
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me")[1]["authenticated"] is False
    assert client.get("/api/dashboard")[0] == 401
    st, b = client.post("/api/auth/login", {"email": email.upper(), "password": "Secret123"})
    assert st == 200
    # password stored hashed
    with app.app_context():
        row = db.query("SELECT password_hash FROM users WHERE email=%s", (email,), one=True)
        assert row["password_hash"] != "Secret123" and row["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_register_validation(client):
    assert client.post("/api/auth/register", {"name": "A", "email": "x@y.com", "password": "Secret123"})[0] == 400
    assert client.post("/api/auth/register", {"name": "Asha", "email": "bad", "password": "Secret123"})[0] == 400
    assert client.post("/api/auth/register", {"name": "Asha", "email": "ok@example.com", "password": "short"})[0] == 400
    assert client.post("/api/auth/register", {"name": "Asha", "email": "ok@example.com", "password": "allletters"})[0] == 400


def test_duplicate_email_and_bad_login(user, app):
    c2 = type(user)(app)
    assert c2.post("/api/auth/register", {"name": "Dup", "email": user.email, "password": "Secret123"})[0] == 409
    st, b = c2.post("/api/auth/login", {"email": user.email, "password": "wrongpass1"})
    assert st == 401 and b["error"] == "Invalid email or password."
    assert c2.post("/api/auth/login", {"email": "nobody@example.com", "password": "wrongpass1"})[0] == 401


def test_csrf_header_required(app):
    r = app.test_client().post("/api/auth/login", json={"email": "a@b.com", "password": "x"})
    assert r.status_code == 403


def test_forgot_and_reset_password(user, app):
    st, b = user.post("/api/auth/forgot-password", {"email": user.email})
    assert st == 200 and "reset_link" in b
    token = b["reset_link"].split("token=")[1]
    c = type(user)(app)
    assert c.post("/api/auth/reset-password", {"token": "garbage", "password": "NewPass123"})[0] == 400
    assert c.post("/api/auth/reset-password", {"token": token, "password": "weak"})[0] == 400
    assert c.post("/api/auth/reset-password", {"token": token, "password": "NewPass123"})[0] == 200
    assert c.post("/api/auth/reset-password", {"token": token, "password": "Another123"})[0] == 400  # single use
    assert c.post("/api/auth/login", {"email": user.email, "password": "Passw0rdTest"})[0] == 401
    assert c.post("/api/auth/login", {"email": user.email, "password": "NewPass123"})[0] == 200
    # unknown email gives the same generic answer and no link
    st, b = c.post("/api/auth/forgot-password", {"email": "ghost@example.com"})
    assert st == 200 and "reset_link" not in b


def test_profile_preferences_password_export_delete(user, app):
    st, b = user.put("/api/profile", {"name": "New Name", "bio": "hi", "household_size": 4, "region": "Pune"})
    assert st == 200 and b["data"]["name"] == "New Name" and b["data"]["profile"]["household_size"] == 4
    assert user.put("/api/profile", {"name": "X"})[0] == 400
    st, b = user.put("/api/profile/preferences", {"diet": "vegan", "cuisines": ["Indian", "Italian"], "allergies": "peanuts", "calorie_target": 1800, "weekly_budget": 2500})
    assert st == 200 and b["data"]["preferences"]["diet"] == "vegan" and b["data"]["preferences"]["cuisines"] == "Indian,Italian"
    assert user.put("/api/profile/preferences", {"calorie_target": 10})[0] == 400
    assert user.post("/api/profile/change-password", {"current_password": "bad", "new_password": "Newer123x"})[0] == 400
    assert user.post("/api/profile/change-password", {"current_password": "Passw0rdTest", "new_password": "Newer123x"})[0] == 200
    assert user.get("/api/profile/export")[0] == 200
    assert user.delete("/api/profile", {"password": "wrong"})[0] == 400
    assert user.delete("/api/profile", {"password": "Newer123x"})[0] == 200
    assert user.get("/api/dashboard")[0] == 401
    with app.app_context():
        assert db.query("SELECT id FROM users WHERE id=%s", (user.id,), one=True) is None
        assert db.query("SELECT COUNT(*) c FROM user_preferences WHERE user_id=%s", (user.id,), one=True)["c"] == 0


# --------------------------------------------------------------- recipes
def test_catalogue_and_filters(user):
    st, b = user.get("/api/recipes?limit=48")
    assert st == 200 and b["data"]["total"] >= 38
    r = b["data"]["items"][0]
    assert r["calories"] and r["cost_per_serving"] is not None
    assert all(x["cuisine"] == "Chinese" for x in user.get("/api/recipes?cuisine=Chinese")[1]["data"]["items"])
    vegan = user.get("/api/recipes?diet=vegan&limit=48")[1]["data"]["items"]
    assert vegan and all(x["diet_type"] == "vegan" for x in vegan)
    veg = user.get("/api/recipes?diet=vegetarian&limit=48")[1]["data"]["items"]
    assert all(x["diet_type"] in ("vegan", "vegetarian") for x in veg) and len(veg) > len(vegan)
    quick = user.get("/api/recipes?max_time=15&limit=48")[1]["data"]["items"]
    assert quick and all(x["total_time"] <= 15 for x in quick)
    assert all(x["difficulty"] == "Easy" for x in user.get("/api/recipes?difficulty=Easy&limit=48")[1]["data"]["items"])
    paneer = user.get("/api/recipes?ingredient=paneer&limit=48")[1]["data"]["items"]
    assert paneer and any("Paneer" in x["name"] for x in paneer)
    assert user.get("/api/recipes?q=dal")[1]["data"]["total"] >= 1
    assert user.get("/api/recipes?q=zzzznothing")[1]["data"]["total"] == 0
    # SQL injection attempts are treated as plain text
    st, b = user.get("/api/recipes?q=' OR 1=1 --&cuisine=x'; DROP TABLE recipes;--")
    assert st == 200 and b["data"]["total"] == 0
    assert user.get("/api/recipes?limit=1")[1]["data"]["pages"] >= 38


def test_recipe_detail_nutrition_and_history(user):
    rid = user.get("/api/recipes?q=Dal Tadka")[1]["data"]["items"][0]["id"]
    st, b = user.get(f"/api/recipes/{rid}")
    d = b["data"]
    assert st == 200 and d["steps"] and d["ingredients"] and d["calories"] > 100 and d["difficulty_analysis"]["level"] in ("Easy", "Medium", "Hard")
    assert any(r["id"] == rid for r in user.get("/api/recipes/recent")[1]["data"])
    assert user.get("/api/recipes/999999")[0] == 404


def test_personal_recipe_crud_and_privacy(user, app):
    payload = {"name": "My Test Curry", "cuisine": "Indian", "diet_type": "vegan", "meal_type": "Dinner", "prep_time": 10, "cook_time": 20, "base_servings": 2,
               "ingredients": [{"name": "Potato", "quantity": "1 1/2", "unit": "piece"}, {"name": "dragon fruit powder", "quantity": 2, "unit": "tsp"}],
               "steps": ["Chop", "Cook"]}
    st, b = user.post("/api/recipes", payload)
    assert st == 201, b
    rid = b["data"]["id"]
    assert b["data"]["is_mine"] and b["data"]["calories"] > 0  # nutrition estimated from known ingredients
    assert b["data"]["ingredients"][0]["quantity"] == 1.5
    assert any(i["name"] == "dragon fruit powder" for i in b["data"]["ingredients"])  # unknown ingredient created
    # validation
    assert user.post("/api/recipes", {**payload, "name": ""})[0] == 400
    assert user.post("/api/recipes", {**payload, "ingredients": []})[0] == 400
    assert user.post("/api/recipes", {**payload, "steps": []})[0] == 400
    assert user.post("/api/recipes", {**payload, "ingredients": [{"name": "x", "quantity": 0, "unit": "g"}]})[0] == 400
    assert user.post("/api/recipes", {**payload, "diet_type": "carnivore"})[0] == 400
    # update
    payload["name"] = "My Test Curry v2"
    st, b = user.put(f"/api/recipes/{rid}", payload)
    assert st == 200 and b["data"]["name"] == "My Test Curry v2"
    assert user.get("/api/recipes?scope=mine")[1]["data"]["total"] == 1
    # another user cannot see, edit or delete it
    other = type(user)(app)
    other.post("/api/auth/register", {"name": "Other", "email": f"o{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123"})
    assert other.get(f"/api/recipes/{rid}")[0] == 404
    assert other.put(f"/api/recipes/{rid}", payload)[0] == 404
    assert other.delete(f"/api/recipes/{rid}")[0] == 404
    assert other.get("/api/recipes?scope=mine")[1]["data"]["total"] == 0
    assert other.post(f"/api/recipes/{rid}/favourite")[0] == 404
    # catalogue recipes cannot be edited
    cat = user.get("/api/recipes?scope=catalogue")[1]["data"]["items"][0]["id"]
    assert user.put(f"/api/recipes/{cat}", payload)[0] == 404
    assert user.delete(f"/api/recipes/{cat}")[0] == 404
    assert user.delete(f"/api/recipes/{rid}")[0] == 200
    assert user.get(f"/api/recipes/{rid}")[0] == 404


def test_favourites_toggle(user):
    rid = user.get("/api/recipes")[1]["data"]["items"][0]["id"]
    assert user.post(f"/api/recipes/{rid}/favourite")[1]["data"]["is_favourite"] is True
    favs = user.get("/api/favourites")[1]["data"]
    assert [f["id"] for f in favs] == [rid]
    assert user.get(f"/api/recipes/{rid}")[1]["data"]["is_favourite"] is True
    assert user.post(f"/api/recipes/{rid}/favourite")[1]["data"]["is_favourite"] is False
    assert user.get("/api/favourites")[1]["data"] == []


def test_fridge_regions_recommended(user):
    st, b = user.post("/api/recipes/by-ingredients", {"ingredients": ["paneer", "spinach", "onion", "tomato"]})
    assert st == 200 and b["data"][0]["name"] in ("Palak Paneer", "Paneer Butter Masala")
    assert len(b["data"][0]["used"]) == 4 and b["data"][0]["match_pct"] >= 50
    assert user.post("/api/recipes/by-ingredients", {"ingredients": []})[0] == 400
    regs = user.get("/api/recipes/regions")[1]["data"]
    assert {"Punjab", "Kerala"} <= {r["region"] for r in regs}
    assert all(r["region"] == "Kerala" for r in user.get("/api/recipes?region=Kerala")[1]["data"]["items"])
    user.put("/api/profile/preferences", {"diet": "vegan", "cuisines": "Chinese", "spice_level": "mild", "allergies": "peanut"})
    rec = user.get("/api/recipes/recommended")[1]["data"]
    assert rec and all(r["diet_type"] == "vegan" for r in rec)
    assert "Peanut Chaat" not in [r["name"] for r in rec] and "Vegetable Poha" not in [r["name"] for r in rec]
    assert rec[0]["match_pct"] >= rec[-1]["match_pct"]


def test_cooked_logs_nutrition(user):
    rid = user.get("/api/recipes?q=Poha")[1]["data"]["items"][0]["id"]
    st, b = user.post(f"/api/recipes/{rid}/cooked", {"log_nutrition": True, "servings": 2, "meal_type": "Breakfast"})
    assert st == 200 and b["data"]["nutrition_logged"]
    day = user.get("/api/nutrition/daily")[1]["data"]
    assert day["logs"][0]["servings"] == 2 and day["totals"]["calories"] > 0


# --------------------------------------------------------------- portion
def test_portion_scaling_fractions_and_units(user):
    body = {"original_servings": 4, "desired_servings": 6, "ingredients": [
        {"name": "wheat flour", "quantity": "1 1/2", "unit": "cup"}, {"name": "salt", "quantity": "1/2", "unit": "tsp"},
        {"name": "onion", "quantity": 2, "unit": "piece"}, {"name": "milk", "quantity": 250, "unit": "ml"}]}
    st, b = user.post("/api/portion/scale", body)
    assert st == 200
    L = {l["name"]: l for l in b["data"]["lines"]}
    assert b["data"]["factor"] == 1.5
    assert L["wheat flour"]["original_display"] == "1 ½" and L["wheat flour"]["scaled_display"] == "2 ¼"
    assert L["salt"]["scaled_display"] == "¾"
    assert L["onion"]["scaled_quantity"] == 3
    assert L["milk"]["scaled_quantity"] == 375
    assert b["data"]["cost"]["scaled_total"] > b["data"]["cost"]["original_total"] > 0
    assert b["data"]["cost"]["scaled_per_serving"] == pytest.approx(b["data"]["cost"]["scaled_total"] / 6, abs=0.02)
    # metric conversion of cups -> ml, and US conversion of ml -> cup
    b2 = user.post("/api/portion/scale", {**body, "convert_system": "metric"})[1]["data"]["lines"][0]
    assert b2["converted_unit"] == "ml" and float(b2["converted_display"]) == pytest.approx(532.3, abs=0.5)
    b3 = user.post("/api/portion/scale", {**body, "convert_system": "us"})[1]["data"]["lines"][3]
    assert b3["converted_unit"] == "cup"
    # halving + custom price + buffer
    st, b = user.post("/api/portion/scale", {"original_servings": 4, "desired_servings": 2, "buffer_percent": 10, "ingredients": [{"name": "saffron", "quantity": 1, "unit": "g", "price": 200}]})
    assert b["data"]["factor"] == 0.55 and b["data"]["lines"][0]["scaled_cost"] == 110
    # validation
    assert user.post("/api/portion/scale", {**body, "desired_servings": 0})[0] == 400
    assert user.post("/api/portion/scale", {**body, "ingredients": []})[0] == 400
    assert user.post("/api/portion/scale", {**body, "ingredients": [{"name": "x", "quantity": "abc", "unit": "g"}]})[0] == 400


def test_portion_convert_and_people(user):
    assert user.post("/api/portion/convert", {"value": 1, "from_unit": "cup", "to_unit": "ml"})[1]["data"]["value"] == pytest.approx(236.588)
    assert user.post("/api/portion/convert", {"value": 8, "from_unit": "oz", "to_unit": "g"})[1]["data"]["value"] == pytest.approx(226.8, abs=0.1)
    st, b = user.post("/api/portion/convert", {"value": 1, "from_unit": "cup", "to_unit": "g", "ingredient": "wheat flour"})
    assert b["data"]["value"] == pytest.approx(130.1, abs=0.5)
    assert user.post("/api/portion/convert", {"value": 1, "from_unit": "cup", "to_unit": "g"})[0] == 400
    st, b = user.post("/api/portion/people", {"adults": 20, "children": 10, "event": "party"})
    assert b["data"]["adult_equivalents"] == 25.5 and b["data"]["recommended_servings"] == 29
    assert user.post("/api/portion/people", {})[0] == 400


# ---------------------------------------------------------------- pantry
def test_pantry_crud_alerts_recommendations(user, app):
    soon = (date.today() + timedelta(days=2)).isoformat()
    old = (date.today() - timedelta(days=1)).isoformat()
    st, b = user.post("/api/pantry", {"name": "Paneer", "quantity": 200, "unit": "g", "expiry_date": soon})
    assert st == 201 and b["data"]["category"] == "Dairy & Eggs" and b["data"]["expiring_soon"] is True
    pid = b["data"]["id"]
    user.post("/api/pantry", {"name": "Milk", "quantity": 1, "unit": "l", "expiry_date": old})
    user.post("/api/pantry", {"name": "Rice", "quantity": 100, "unit": "g", "min_quantity": 500})
    user.post("/api/pantry", {"name": "Spinach", "quantity": 300, "unit": "g", "expiry_date": soon})
    user.post("/api/pantry", {"name": "Onion", "quantity": 4, "unit": "piece"})
    user.post("/api/pantry", {"name": "Tomato", "quantity": 4, "unit": "piece"})
    al = user.get("/api/pantry/alerts")[1]["data"]
    assert {i["name"] for i in al["expiring"]} == {"paneer", "spinach"} and [i["name"] for i in al["expired"]] == ["milk"] and [i["name"] for i in al["low"]] == ["rice"]
    assert len(user.get("/api/pantry?status=low")[1]["data"]) == 1
    assert len(user.get("/api/pantry?category=Dairy %26 Eggs")[1]["data"]) == 2
    st, b = user.put(f"/api/pantry/{pid}", {"name": "Paneer", "quantity": 350, "unit": "g", "expiry_date": soon})
    assert b["data"]["quantity"] == 350
    assert user.patch(f"/api/pantry/{pid}/quantity", {"quantity": 50})[1]["data"]["quantity"] == 50
    assert user.post("/api/pantry", {"name": "", "quantity": 1})[0] == 400
    assert user.post("/api/pantry", {"name": "X", "quantity": -1})[0] == 400
    assert user.post("/api/pantry", {"name": "X", "quantity": 1, "expiry_date": "not-a-date"})[0] == 400
    rec = user.get("/api/pantry/recommendations")[1]["data"]
    assert rec and rec[0]["match_pct"] > 0
    zw = user.get("/api/pantry/zero-waste")[1]["data"]
    assert {i["name"] for i in zw["expiring_items"]} == {"paneer", "spinach"} and zw["recipes"] and zw["recipes"][0]["name"] == "Palak Paneer"
    # privacy
    other = type(user)(app)
    other.post("/api/auth/register", {"name": "Other", "email": f"o{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123"})
    assert other.get("/api/pantry")[1]["data"] == []
    assert other.put(f"/api/pantry/{pid}", {"name": "x", "quantity": 1})[0] == 404
    assert other.delete(f"/api/pantry/{pid}")[0] == 404
    assert user.delete(f"/api/pantry/{pid}")[0] == 200
    assert user.delete(f"/api/pantry/{pid}")[0] == 404


# --------------------------------------------------------------- planner
def test_meal_plan_generate_edit_replace(user, app):
    user.put("/api/profile/preferences", {"diet": "vegetarian", "calorie_target": 2000, "weekly_budget": 2000})
    st, b = user.post("/api/planner/generate", {"diet": "vegetarian", "calorie_target": 1800, "weekly_budget": 2500, "name": "Test week"})
    assert st == 201, b
    p = b["data"]
    assert p["generation"]["mode"] == "fallback" and p["generation"]["notice"]
    assert len(p["days"]) == 7 and all(len(d["items"]) == 4 for d in p["days"])
    assert {i["meal_type"] for d in p["days"] for i in d["items"]} == {"Breakfast", "Lunch", "Dinner", "Snacks"}
    assert abs(p["avg_calories"] - 1800) < 450
    assert p["total_cost"] <= 2500 * 1.15
    veg_ok = {"vegan", "vegetarian"}
    with app.app_context():
        for d in p["days"]:
            for i in d["items"]:
                assert db.query("SELECT diet_type FROM recipes WHERE id=%s", (i["recipe_id"],), one=True)["diet_type"] in veg_ok
    pid = p["id"]
    item = p["days"][0]["items"][0]
    st, b = user.post(f"/api/planner/{pid}/items/{item['id']}/replace", {})
    assert st == 200 and b["data"]["days"][0]["items"][0]["recipe_id"] != item["recipe_id"]
    st, b = user.put(f"/api/planner/{pid}/items/{item['id']}", {"servings": 2})
    assert b["data"]["days"][0]["items"][0]["servings"] == 2
    rid = user.get("/api/recipes?q=Poha")[1]["data"]["items"][0]["id"]
    st, b = user.post(f"/api/planner/{pid}/items/{item['id']}/replace", {"recipe_id": rid})
    assert b["data"]["days"][0]["items"][0]["recipe_id"] == rid
    assert user.post(f"/api/planner/{pid}/items", {"day_index": 2, "meal_type": "Snacks", "recipe_id": rid, "servings": 1})[0] == 201
    assert user.post(f"/api/planner/{pid}/items", {"day_index": 9, "meal_type": "Snacks", "recipe_id": rid})[0] == 400
    assert user.post(f"/api/planner/{pid}/items/{item['id']}/log", {})[0] == 200
    assert user.get("/api/nutrition/daily")[1]["data"]["logs"]
    st, b = user.put(f"/api/planner/{pid}", {"name": "Renamed", "week_start": "2026-01-05", "weekly_budget": 100, "calorie_target": 1700})
    assert b["data"]["name"] == "Renamed" and b["data"]["within_budget"] is False
    assert user.delete(f"/api/planner/{pid}/items/{item['id']}")[0] == 200
    assert len(user.get("/api/planner")[1]["data"]) == 1
    other = type(user)(app)
    other.post("/api/auth/register", {"name": "Other", "email": f"o{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123"})
    assert other.get(f"/api/planner/{pid}")[0] == 404
    assert other.delete(f"/api/planner/{pid}")[0] == 404
    assert user.delete(f"/api/planner/{pid}")[0] == 200


def test_vegan_plan_and_impossible_diet(user):
    st, b = user.post("/api/planner/generate", {"diet": "vegan", "calorie_target": 2200, "weekly_budget": 0})
    assert st == 201
    assert user.post("/api/planner/generate", {"diet": "vegan", "calorie_target": 100})[0] == 400


# ------------------------------------------------------------- nutrition
def test_nutrition_tracker(user):
    today = date.today().isoformat()
    rid = user.get("/api/recipes?q=Chole")[1]["data"]["items"][0]
    st, b = user.post("/api/nutrition/log", {"recipe_id": rid["id"], "servings": 1.5, "meal_type": "Lunch"})
    assert st == 201
    assert b["data"]["totals"]["calories"] == pytest.approx(float(rid["calories"]) * 1.5, abs=0.2)
    st, b = user.post("/api/nutrition/log", {"food_name": "Banana", "calories": 105, "protein": 1.3, "carbs": 27, "fat": 0.4, "meal_type": "Snacks"})
    d = b["data"]
    assert d["totals"]["protein"] > 1.3 and d["by_meal"]["Snacks"] == 105 and 0 < d["percent"]["calories"] < 100
    assert user.post("/api/nutrition/log", {"food_name": "x"})[0] == 400
    assert user.post("/api/nutrition/log", {"food_name": "x", "calories": -5})[0] == 400
    user.post("/api/nutrition/log", {"food_name": "Old meal", "calories": 500, "date": (date.today() - timedelta(days=2)).isoformat()})
    w = user.get("/api/nutrition/weekly")[1]["data"]
    assert len(w["days"]) == 7 and w["days_logged"] == 2 and w["days"][-1]["calories"] > 0 and w["days"][4]["calories"] == 500
    lid = b["data"]["logs"][0]["id"]
    assert user.delete(f"/api/nutrition/log/{lid}")[0] == 200
    assert user.delete(f"/api/nutrition/log/{lid}")[0] == 404


# --------------------------------------------------------------- grocery
def test_grocery_from_plan_and_crud(user, app):
    user.post("/api/planner/generate", {"diet": "vegan", "calorie_target": 2000})
    pid = user.get("/api/planner")[1]["data"][0]["id"]
    user.post("/api/pantry", {"name": "onion", "quantity": 100, "unit": "piece"})
    st, b = user.post("/api/grocery/from-plan", {"plan_id": pid, "use_pantry": True})
    assert st == 201
    lst = b["data"]
    assert lst["items"] and lst["totals"]["estimated"] > 0
    assert "onion" in lst["covered_by_pantry"] and "onion" not in [i["name"] for i in lst["items"]]
    names = [i["name"] for i in lst["items"]]
    assert len(names) == len(set(names)), "ingredients must be merged"
    st, b2 = user.post("/api/grocery/from-plan", {"plan_id": pid, "use_pantry": False})
    assert "onion" in [i["name"] for i in b2["data"]["items"]]
    lid = b2["data"]["id"]
    item = b2["data"]["items"][0]
    # custom item, edit quantity (price scales), toggle, delete
    st, b = user.post(f"/api/grocery/lists/{lid}/items", {"name": "Dark chocolate", "quantity": 2, "unit": "piece", "est_price": 80, "category": "Snacks & Beverages"})
    assert st == 201 and any(i["name"] == "dark chocolate" and i["est_price"] == 80 for i in b["data"]["items"])
    old_price, old_qty = item["est_price"], item["quantity"]
    st, b = user.put(f"/api/grocery/lists/{lid}/items/{item['id']}", {"quantity": old_qty * 2})
    upd = next(i for i in b["data"]["items"] if i["id"] == item["id"])
    assert upd["est_price"] == pytest.approx(old_price * 2, abs=0.02)
    st, b = user.post(f"/api/grocery/lists/{lid}/items/{item['id']}/toggle")
    assert next(i for i in b["data"]["items"] if i["id"] == item["id"])["purchased"] is True and b["data"]["totals"]["spent"] > 0
    st, b = user.post(f"/api/grocery/lists/{lid}/move-to-pantry")
    assert b["data"]["moved"] == 1
    assert any(p["name"] == item["name"] for p in user.get("/api/pantry")[1]["data"])
    assert user.post(f"/api/grocery/lists/{lid}/items", {"name": ""})[0] == 400
    other = type(user)(app)
    other.post("/api/auth/register", {"name": "Other", "email": f"o{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123"})
    assert other.get(f"/api/grocery/lists/{lid}")[0] == 404
    assert other.post(f"/api/grocery/lists/{lid}/items", {"name": "x"})[0] == 404
    assert other.post("/api/grocery/from-plan", {"plan_id": pid})[0] == 404
    assert user.delete(f"/api/grocery/lists/{lid}")[0] == 200
    st, b = user.post("/api/grocery/lists", {"name": "Manual"})
    assert st == 201 and b["data"]["items"] == []


def test_grocery_from_recipe_scales(user):
    r = user.get("/api/recipes?q=Palak Paneer")[1]["data"]["items"][0]
    one = user.post("/api/grocery/from-recipe", {"recipe_id": r["id"], "servings": r["base_servings"]})[1]["data"]
    two = user.post("/api/grocery/from-recipe", {"recipe_id": r["id"], "servings": r["base_servings"] * 2})[1]["data"]
    assert two["totals"]["estimated"] == pytest.approx(one["totals"]["estimated"] * 2, rel=0.1)


# -------------------------------------------------------------------- AI
def test_ai_fallback_modes_are_labelled(user):
    assert user.get("/api/ai/status")[1]["data"] == {"configured": False, "provider": None, "model": None, "mode": "fallback"}
    st, b = user.post("/api/ai/generate-recipe", {"ingredients": ["paneer", "spinach", "onion"], "diet": "vegetarian", "servings": 2})
    d = b["data"]
    assert st == 200 and d["mode"] == "fallback" and "not generated by an AI" in d["notice"] and d["source"] == "catalogue"
    assert d["recipe"]["name"] == "Palak Paneer"
    st, b = user.post("/api/ai/generate-recipe", {"ingredients": ["cauliflower", "peas", "ginger"], "cuisine": "Chinese", "diet": "vegan", "servings": 3})
    d = b["data"]
    assert d["recipe"]["base_servings"] == 3 and d["recipe"]["steps"] and d["recipe"]["ingredients"] and d["recipe"]["nutrition"]["calories"] > 0
    st, b = user.post("/api/ai/generate-recipe", {"ingredients": ["chicken", "tomato"], "diet": "vegan"})
    assert any("not vegan" in w for w in b["data"]["warnings"])
    assert user.post("/api/ai/generate-recipe", {"ingredients": []})[0] == 400
    st, b = user.post("/api/ai/leftovers", {"ingredients": ["cooked rice", "carrot", "peas"], "servings": 2})
    assert st == 200 and b["data"]["mode"] == "fallback" and b["data"]["recipe"]
    st, b = user.post("/api/ai/budget-chef", {"budget": 120, "servings": 2, "diet": "vegan"})
    opts = b["data"]["options"]
    assert opts and all(o["total_cost"] <= 120 and o["diet_type"] == "vegan" for o in opts) and b["data"]["mode"] == "fallback"
    assert user.post("/api/ai/budget-chef", {"budget": 1})[0] == 400
    st, b = user.post("/api/ai/substitute", {"ingredient": "butter"})
    assert b["data"]["mode"] == "fallback" and any("Ghee" in s["name"] for s in b["data"]["substitutes"])
    assert user.post("/api/ai/substitute", {"ingredient": "unobtainium"})[1]["data"]["substitutes"] == []
    st, b = user.post("/api/ai/assistant", {"message": "What is a substitute for paneer?"})
    assert "tofu" in b["data"]["reply"].lower() and b["data"]["mode"] == "fallback"
    assert "10" in user.post("/api/ai/assistant", {"message": "how long to boil eggs"})[1]["data"]["reply"]
    assert user.post("/api/ai/assistant", {"message": ""})[0] == 400
    assert user.post("/api/ai/zero-waste", {})[0] == 400  # nothing expiring yet
    user.post("/api/pantry", {"name": "spinach", "quantity": 200, "unit": "g", "expiry_date": (date.today() + timedelta(days=1)).isoformat()})
    st, b = user.post("/api/ai/zero-waste", {})
    assert st == 200 and b["data"]["expiring_items"] == ["spinach"] and b["data"]["recipe"]


def test_ai_generated_recipe_can_be_saved(user):
    d = user.post("/api/ai/generate-recipe", {"ingredients": ["broccoli", "tofu", "garlic"], "cuisine": "Chinese", "diet": "vegan"})[1]["data"]
    rec = d["recipe"]
    rec["is_ai_generated"] = True
    st, b = user.post("/api/recipes", rec)
    assert st == 201 and b["data"]["is_mine"]


class FakeResp:
    def __init__(self, code, data): self.status_code, self._d, self.text = code, data, json.dumps(data)
    def json(self): return self._d


AI_RECIPE = {"name": "Garlic Tofu Bowl", "description": "Quick bowl", "cuisine": "Chinese", "diet_type": "vegan", "meal_type": "Dinner", "prep_time": 10, "cook_time": 15,
             "servings": 2, "difficulty": "Easy", "ingredients": [{"name": "tofu", "quantity": 250, "unit": "g"}, {"name": "garlic", "quantity": "3", "unit": "cloves"}, {"name": "soy sauce", "quantity": 2, "unit": "tbsp"}],
             "steps": ["1. Press tofu", "2. Fry", "3. Add sauce"], "nutrition_per_serving": {"calories": 320, "protein": 22, "carbs": 12, "fat": 20, "fiber": 3},
             "serving_suggestions": "With rice", "tips": "Press well", "estimated_cost_per_serving": 60}


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_ai_live_path_with_mocked_http(user, app, monkeypatch, provider):
    import requests
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw))
        text = "```json\n" + json.dumps(AI_RECIPE) + "\n```"
        if provider == "anthropic":
            assert url.endswith("/v1/messages") and kw["headers"]["x-api-key"] == "k"
            return FakeResp(200, {"content": [{"type": "text", "text": text}]})
        assert url.endswith("/chat/completions") and kw["headers"]["Authorization"] == "Bearer k"
        return FakeResp(200, {"choices": [{"message": {"content": text}}]})

    monkeypatch.setattr(requests, "post", fake_post)
    app.config.update(ANTHROPIC_API_KEY="k" if provider == "anthropic" else "", OPENAI_API_KEY="k" if provider == "openai" else "")
    try:
        st, b = user.post("/api/ai/generate-recipe", {"ingredients": ["tofu", "garlic"], "diet": "vegan"})
        d = b["data"]
        assert st == 200 and d["mode"] == "ai" and d["recipe"]["name"] == "Garlic Tofu Bowl"
        assert d["recipe"]["steps"][0] == "Press tofu" and d["recipe"]["nutrition"]["calories"] == 320
        assert user.get("/api/ai/status")[1]["data"]["configured"] is True
        assert calls and "tofu, garlic" in json.dumps(calls[0][1]["json"])
        # assistant returns plain text
        monkeypatch.setattr(requests, "post", lambda url, **kw: FakeResp(200, {"content": [{"type": "text", "text": "Use tofu."}]} if provider == "anthropic" else {"choices": [{"message": {"content": "Use tofu."}}]}))
        st, b = user.post("/api/ai/assistant", {"message": "hello", "history": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]})
        assert b["data"] == {"mode": "ai", "model": ai.DEFAULT_MODELS[provider], "reply": "Use tofu."}
        # provider error -> labelled fallback, not a crash
        monkeypatch.setattr(requests, "post", lambda url, **kw: FakeResp(500, {"error": "boom"}))
        st, b = user.post("/api/ai/generate-recipe", {"ingredients": ["paneer", "spinach"]})
        assert st == 200 and b["data"]["mode"] == "fallback" and "could not be reached" in b["data"]["notice"]
        # garbage JSON -> fallback
        monkeypatch.setattr(requests, "post", lambda url, **kw: FakeResp(200, {"content": [{"type": "text", "text": "sorry, no"}]} if provider == "anthropic" else {"choices": [{"message": {"content": "sorry, no"}}]}))
        assert user.post("/api/ai/generate-recipe", {"ingredients": ["paneer"]})[1]["data"]["mode"] == "fallback"
    finally:
        app.config.update(ANTHROPIC_API_KEY="", OPENAI_API_KEY="")


def test_ai_meal_plan_with_mocked_llm(user, app, monkeypatch):
    import requests
    with app.app_context():
        veg = db.query("SELECT r.id, r.meal_type FROM recipes r WHERE r.user_id IS NULL AND r.diet_type IN ('vegan','vegetarian')")
    by = {}
    for r in veg:
        by.setdefault(r["meal_type"], []).append(r["id"])
    days = [{m: {"recipe_id": by[m][i % len(by[m])], "servings": 1} for m in ("Breakfast", "Lunch", "Dinner", "Snacks")} for i in range(7)]
    days[0]["Lunch"] = {"recipe_id": 999999, "servings": 1}  # invalid id gets repaired by the rule engine
    monkeypatch.setattr(requests, "post", lambda url, **kw: FakeResp(200, {"content": [{"type": "text", "text": json.dumps({"days": days})}]}))
    app.config.update(ANTHROPIC_API_KEY="k")
    try:
        st, b = user.post("/api/planner/generate", {"diet": "vegetarian", "calorie_target": 2000})
        assert st == 201 and b["data"]["generation"]["mode"] == "ai" and b["data"]["generated_by"] == "ai"
        assert all(len(d["items"]) == 4 for d in b["data"]["days"])
    finally:
        app.config.update(ANTHROPIC_API_KEY="")


# ------------------------------------------------------- dashboard / misc
def test_dashboard_and_public_endpoints(user, client):
    st, b = user.get("/api/dashboard")
    d = b["data"]
    assert st == 200 and d["name"] == "Test Cook" and d["stats"]["recipes"] >= 38 and "nutrition" in d and d["alerts"]["count"] == 0
    rid = user.get("/api/recipes")[1]["data"]["items"][0]["id"]
    user.get(f"/api/recipes/{rid}")
    assert [r["id"] for r in user.get("/api/dashboard")[1]["data"]["recent"]] == [rid]
    st, b = client.get("/api/public/featured")
    assert st == 200 and len(b["data"]["recipes"]) == 6
    assert client.get("/healthz")[0] == 200
    assert client.get("/api/nope")[0] == 404


def test_pages_render(app):
    c = app.test_client()
    assert c.get("/").status_code == 200
    assert c.get("/login").status_code == 200
    assert c.get("/app").status_code == 302  # requires login
    assert c.get("/nonexistent").status_code == 404


def test_calc_units():
    assert calc.parse_quantity("2 1/4") == 2.25 and calc.parse_quantity("¾") == 0.75
    with pytest.raises(ValueError):
        calc.parse_quantity("1/0")
    assert calc.fmt_fraction(0.333) == "⅓" and calc.fmt_fraction(2.5) == "2 ½"
    d = calc.analyze_difficulty(["a"] * 3, 15, 5)
    assert d["level"] == "Easy"
    assert calc.analyze_difficulty(["a"] * 10, 120, 20)["level"] == "Hard"


def test_persistence_across_app_instances(user, app):
    """Data written through the API is really in MySQL (visible from a brand-new connection)."""
    user.post("/api/pantry", {"name": "Persist Test", "quantity": 1})
    import pymysql
    from tests.conftest import _db_cfg
    c = _db_cfg()
    conn = pymysql.connect(host=c["host"], user=c["user"], password=c["password"], database=c["database"])
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM pantry_items WHERE user_id=%s AND name='persist test'", (user.id,))
        assert cur.fetchone()[0] == 1
    conn.close()
