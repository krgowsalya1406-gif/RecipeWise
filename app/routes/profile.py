from flask import Blueprint, session, g
from werkzeug.security import generate_password_hash, check_password_hash
from .. import db
from ..utils import (ApiError, ok, get_json, login_required, v_str, v_int, v_num, v_choice, v_list, check_password)
from .auth import user_payload

bp = Blueprint("profile", __name__, url_prefix="/api/profile")


@bp.get("")
@login_required
def get_profile():
    return ok(user_payload(g.uid))


@bp.put("")
@login_required
def update_profile():
    d = get_json()
    name = v_str(d, "name", required=True, min_len=2, max_len=100, label="Name")
    db.execute("UPDATE users SET name=%s WHERE id=%s", (name, g.uid))
    db.execute("UPDATE user_profiles SET bio=%s, phone=%s, region=%s, household_size=%s, avatar_emoji=%s WHERE user_id=%s",
               (v_str(d, "bio", max_len=500), v_str(d, "phone", max_len=30), v_str(d, "region", max_len=80),
                v_int(d, "household_size", minimum=1, maximum=50, default=2, label="Household size"),
                v_str(d, "avatar_emoji", max_len=8, default="🧑‍🍳"), g.uid))
    return ok(user_payload(g.uid))


@bp.put("/preferences")
@login_required
def update_preferences():
    d = get_json()
    cuisines = d.get("cuisines", "")
    if isinstance(cuisines, list):
        cuisines = ",".join(str(c).strip() for c in cuisines if str(c).strip())
    allergies = d.get("allergies", "")
    if isinstance(allergies, list):
        allergies = ",".join(str(c).strip() for c in allergies if str(c).strip())
    disliked = d.get("disliked", "")
    if isinstance(disliked, list):
        disliked = ",".join(str(c).strip() for c in disliked if str(c).strip())
    cur = v_str(d, "currency", max_len=4, default="₹")
    db.execute(
        "UPDATE user_preferences SET diet=%s, cuisines=%s, allergies=%s, disliked=%s, spice_level=%s, calorie_target=%s, protein_target=%s, "
        "carbs_target=%s, fat_target=%s, weekly_budget=%s, currency=%s, unit_system=%s WHERE user_id=%s",
        (v_choice(d, "diet", ["any", "vegetarian", "non-vegetarian", "vegan"], default="any"), str(cuisines)[:255], str(allergies)[:255], str(disliked)[:255],
         v_choice(d, "spice_level", ["mild", "medium", "hot"], default="medium"),
         v_int(d, "calorie_target", minimum=800, maximum=6000, default=2000, label="Calorie target"),
         v_int(d, "protein_target", minimum=10, maximum=400, default=75, label="Protein target"),
         v_int(d, "carbs_target", minimum=20, maximum=800, default=250, label="Carbs target"),
         v_int(d, "fat_target", minimum=10, maximum=300, default=65, label="Fat target"),
         v_num(d, "weekly_budget", minimum=0, maximum=10000000, default=3000, label="Weekly budget"),
         cur, v_choice(d, "unit_system", ["metric", "us"], default="metric"), g.uid))
    return ok(user_payload(g.uid))


@bp.post("/change-password")
@login_required
def change_password():
    d = get_json()
    row = db.query("SELECT password_hash FROM users WHERE id=%s", (g.uid,), one=True)
    if not check_password_hash(row["password_hash"], str(d.get("current_password") or "")):
        raise ApiError(400, "Current password is incorrect.")
    check_password(d.get("new_password"))
    db.execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(d["new_password"]), g.uid))
    return ok({"message": "Password changed."})


@bp.get("/export")
@login_required
def export_data():
    uid = g.uid
    data = {
        "account": user_payload(uid),
        "my_recipes": db.query("SELECT id, name, description, cuisine, diet_type, meal_type, total_time, base_servings, steps FROM recipes WHERE user_id=%s", (uid,)),
        "favourites": db.query("SELECT recipe_id, created_at FROM favourites WHERE user_id=%s", (uid,)),
        "pantry": db.query("SELECT name, category, quantity, unit, min_quantity, expiry_date FROM pantry_items WHERE user_id=%s", (uid,)),
        "meal_plans": db.query("SELECT id, name, week_start, diet, calorie_target, weekly_budget FROM meal_plans WHERE user_id=%s", (uid,)),
        "shopping_lists": db.query("SELECT l.id, l.name, i.name AS item, i.quantity, i.unit, i.purchased FROM shopping_lists l "
                                   "LEFT JOIN shopping_list_items i ON i.list_id=l.id WHERE l.user_id=%s", (uid,)),
        "nutrition_logs": db.query("SELECT food_name, meal_type, servings, calories, protein, carbs, fat, log_date FROM nutrition_logs WHERE user_id=%s", (uid,)),
    }
    return ok(data)


@bp.delete("")
@login_required
def delete_account():
    d = get_json()
    row = db.query("SELECT password_hash FROM users WHERE id=%s", (g.uid,), one=True)
    if not check_password_hash(row["password_hash"], str(d.get("password") or "")):
        raise ApiError(400, "Password is incorrect.")
    db.execute("DELETE FROM users WHERE id=%s", (g.uid,))
    session.clear()
    return ok({"message": "Your account and all its data were deleted."})
