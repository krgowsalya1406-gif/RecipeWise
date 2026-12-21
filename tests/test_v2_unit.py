"""Pure-logic tests for the 2.0 modules (no database or network needed)."""
import base64
import pytest
from app.services import importer, vision
from app.routes import v2

PAGE = """<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"WebSite","name":"x"},
{"@type":"Recipe","name":"Lemon Rice","description":"Tangy &amp; quick","recipeYield":"4 servings","prepTime":"PT10M","cookTime":"PT1H5M",
 "recipeCuisine":"South Indian","image":["https://img.example/a.jpg"],
 "recipeIngredient":["2 cups cooked rice","1 1/2 tbsp oil","1/2 tsp turmeric","salt, to taste","2 lemons"],
 "recipeInstructions":[{"@type":"HowToStep","text":"Heat oil."},{"@type":"HowToSection","itemListElement":[{"@type":"HowToStep","text":"Add rice."}]}],
 "nutrition":{"@type":"NutritionInformation","calories":"320 calories","proteinContent":"6 g"}}]}
</script></head></html>"""


def test_parse_recipe_html():
    r = importer.parse_recipe_html(PAGE, "https://www.example.com/lemon-rice")
    assert r["name"] == "Lemon Rice" and r["base_servings"] == 4 and r["description"] == "Tangy & quick"
    assert (r["prep_time"], r["cook_time"]) == (10, 65)
    assert r["steps"] == ["Heat oil.", "Add rice."]
    assert r["image_url"].startswith("https://") and r["nutrition"]["calories"] == 320
    ings = {i["name"]: i for i in r["ingredients"]}
    assert ings["cooked rice"]["quantity"] == 2 and ings["cooked rice"]["unit"] == "cup"
    assert ings["oil"]["quantity"] == 1.5 and ings["oil"]["unit"] == "tbsp"
    assert ings["salt"]["note"] == "to taste" and ings["lemons"]["unit"] == "piece"


def test_no_structured_data_is_an_honest_error():
    with pytest.raises(importer.ImportError_):
        importer.parse_recipe_html("<html><body><h1>Just a blog</h1></body></html>")


@pytest.mark.parametrize("url", ["ftp://x.com/a", "javascript:alert(1)", "http://localhost/admin", "http://127.0.0.1:5000/",
                                 "http://169.254.169.254/latest/meta-data", "https://www.youtube.com/watch?v=abc", "not a url"])
def test_blocked_urls(url):
    with pytest.raises(importer.ImportError_):
        importer.check_url(url)


def test_duration():
    assert importer.parse_duration("PT1H30M") == 90 and importer.parse_duration("PT45M") == 45 and importer.parse_duration("bad") == 0


def test_data_url_validation():
    good = "data:image/jpeg;base64," + base64.b64encode(b"x" * 500).decode()
    assert vision.decode_data_url(good)[0] == "image/jpeg"
    for bad in ("hello", "data:text/html;base64,AAAA", "data:image/png;base64,@@@", "data:image/png;base64," + base64.b64encode(b"x").decode(), None):
        with pytest.raises(ValueError):
            vision.decode_data_url(bad)
    huge = "data:image/png;base64," + base64.b64encode(b"x" * (vision.MAX_IMAGE_BYTES + 1)).decode()
    with pytest.raises(ValueError):
        vision.decode_data_url(huge)


def test_clean_items_drops_junk(monkeypatch):
    monkeypatch.setattr(vision.calc, "find_ingredient", lambda n: None)   # skip the DB lookup
    out = vision.clean_items([{"name": "  Tomato ", "quantity": "3", "unit": "pcs", "confidence": "high", "perishable": True, "shelf_days": 5},
                              {"name": ""}, "junk", {"name": "milk", "quantity": -2, "unit": "weird"}])
    assert [i["name"] for i in out] == ["tomato", "milk"]
    assert out[0]["quantity"] == 3 and out[0]["unit"] == "piece" and out[0]["shelf_days"] == 5
    assert out[1]["quantity"] == 1 and out[1]["unit"] == "piece"
    r = vision.clean_items([{"name": "rice", "quantity": 1, "unit": "kg", "price": "55.5"}], with_price=True)
    assert r[0]["price"] == 55.5


def test_family_combine_and_pick():
    members = [{"diet": "vegetarian", "allergies": ["peanut"], "dislikes": [], "favourites": ["paneer"]},
               {"diet": "any", "allergies": [], "dislikes": ["brinjal"], "favourites": []}]
    shared = v2.combine(members)
    assert shared["diet"] == "vegetarian" and shared["allergies"] == ["peanut"] and shared["dislikes"] == ["brinjal"]
    cards = [{"id": 1, "name": "Paneer Curry", "diet_type": "vegetarian", "meal_type": "Lunch", "total_time": 30},
             {"id": 2, "name": "Chicken Curry", "diet_type": "non-vegetarian", "meal_type": "Lunch", "total_time": 20},
             {"id": 3, "name": "Peanut Chutney", "diet_type": "vegan", "meal_type": "Lunch", "total_time": 5},
             {"id": 4, "name": "Brinjal Fry", "diet_type": "vegan", "meal_type": "Lunch", "total_time": 15},
             {"id": 5, "name": "Dal", "diet_type": "vegan", "meal_type": "Lunch", "total_time": 25}]
    names = {1: ["paneer", "onion"], 2: ["chicken"], 3: ["peanuts", "chilli"], 4: ["brinjal"], 5: ["lentils"]}
    got = [c["id"] for c in v2.pick_for(shared, cards, names)]
    assert got == [1, 5]


def test_last_months_wraps_year():
    from datetime import date
    assert v2.last_months(3, date(2026, 1, 15)) == ["2025-11", "2025-12", "2026-01"]


def test_pantry_prediction_needs_history_then_estimates():
    from datetime import date, timedelta
    from app.services import predict
    today = date(2026, 12, 21)
    d = lambda n: today - timedelta(days=n)
    assert predict.predict([], 5, today) is None
    assert predict.predict([(d(1), 0.5)], 5, today) is None                       # one use is not a pattern
    assert predict.predict([(d(1), 0.5), (d(0), 0.5)], 5, today) is None          # all within 2 days
    p = predict.predict([(d(9), 0.5), (d(4), 0.5), (d(0), 1.0)], 2.0, today)      # 2 kg used over 10 days -> 0.2/day
    assert p["daily_use"] == 0.2 and p["days_left"] == 10.0 and p["restock"] is False and p["confidence"] == "medium"
    assert p["runs_out_on"] == (today + timedelta(days=10)).isoformat()
    low = predict.predict([(d(9), 0.5), (d(4), 0.5), (d(0), 1.0)], 0.5, today)
    assert low["restock"] is True and low["suggested_buy"] == 2.3                 # wants ~14 days of stock (2.8) minus 0.5 left
    old = predict.predict([(d(90), 1), (d(80), 1)], 3, today)                      # outside the 60-day window
    assert old is None


def test_extras_helpers():
    from app.routes import extras
    assert extras.core_ingredients(["Salt", "tomato", "water", "egg"]) == ["tomato", "egg"]
    card = {"name": "Sakkarai Pongal", "description": "sweet rice"}
    assert extras.keyword_hit(card, ["rice", "jaggery"], extras.FESTIVALS["pongal"][2]) >= 2
    assert extras._sub_lookup_name("Ghee or vegetable oil") == "ghee"
    assert extras._sub_lookup_name("Water + 1 tbsp cream per cup") == "water"
    assert set(extras.MOODS) >= {"tired", "sick"} and all(len(v) == 4 for v in extras.MOODS.values())
