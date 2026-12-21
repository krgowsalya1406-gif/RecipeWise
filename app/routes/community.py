"""Recipe Community: publish your own recipes, like / comment / rate, follow cooks, search, report.
Posts only ever expose the recipe the author chose to publish. Rendering is plain text on the client."""
from flask import Blueprint, g, request, Response
from .. import db
from ..utils import ApiError, ok, get_json, login_required, v_str, v_int
from ..services import vision
from ..services.recipe_store import load_recipe, save_recipe, clean_recipe_payload

bp = Blueprint("community", __name__, url_prefix="/api/community")
PAGE = 12
AUTO_HIDE_REPORTS = 3
MAX_PHOTO_BYTES = 600 * 1024

POST_SQL = (
    "SELECT p.id, p.user_id, p.recipe_id, p.caption, (p.photo IS NOT NULL) AS has_photo, p.created_at, u.name AS author, "
    "r.name, r.description, r.cuisine, r.diet_type, r.meal_type, r.total_time, r.difficulty, r.image_url, "
    "(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id) AS likes, "
    "(SELECT COUNT(*) FROM community_comments c WHERE c.post_id=p.id) AS comments, "
    "(SELECT AVG(s.stars) FROM community_ratings s WHERE s.post_id=p.id) AS avg_rating, "
    "(SELECT COUNT(*) FROM community_ratings s WHERE s.post_id=p.id) AS rating_count, "
    "(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id AND l.user_id=%s) AS liked, "
    "(SELECT s.stars FROM community_ratings s WHERE s.post_id=p.id AND s.user_id=%s) AS my_rating, "
    "(SELECT COUNT(*) FROM community_follows f WHERE f.follower_id=%s AND f.followee_id=p.user_id) AS following "
    "FROM community_posts p JOIN users u ON u.id=p.user_id JOIN recipes r ON r.id=p.recipe_id WHERE p.hidden=0 ")


def _shape(r):
    r["has_photo"] = bool(r["has_photo"])
    r["liked"], r["following"] = bool(r["liked"]), bool(r["following"])
    r["is_mine"] = r["user_id"] == g.uid
    r["avg_rating"] = round(float(r["avg_rating"]), 1) if r["avg_rating"] is not None else None
    for k in ("likes", "comments", "rating_count"):
        r[k] = int(r[k])
    return r


def _post_or_404(pid):
    row = db.query(POST_SQL + "AND p.id=%s", (g.uid, g.uid, g.uid, pid), one=True)
    if not row:
        raise ApiError(404, "Post not found.")
    return _shape(row)


@bp.post("/posts")
@login_required
def publish():
    d = get_json()
    rid = v_int(d, "recipe_id", required=True, label="Recipe")
    rec = db.query("SELECT id FROM recipes WHERE id=%s AND user_id=%s", (rid, g.uid), one=True)
    if not rec:
        raise ApiError(404, "You can only publish your own recipes.")
    if db.query("SELECT id FROM community_posts WHERE recipe_id=%s", (rid,), one=True):
        raise ApiError(409, "That recipe is already published.")
    photo = d.get("photo")
    if photo:
        try:
            _, b64 = vision.decode_data_url(photo)
        except ValueError as e:
            raise ApiError(400, str(e))
        if len(b64) * 3 // 4 > MAX_PHOTO_BYTES:
            raise ApiError(400, "That photo is too large for a post (max about 600 KB).")
    pid = db.execute("INSERT INTO community_posts (user_id, recipe_id, caption, photo) VALUES (%s,%s,%s,%s)",
                     (g.uid, rid, v_str(d, "caption", max_len=500), photo or None))
    return ok(_post_or_404(pid), 201)


@bp.get("/posts")
@login_required
def list_posts():
    where, args = "", [g.uid, g.uid, g.uid]
    q = request.args.get("q", "").strip()[:80]
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where += "AND (r.name LIKE %s OR p.caption LIKE %s OR u.name LIKE %s) "
        args += [like] * 3
    scope = request.args.get("scope", "")
    if scope == "following":
        where += "AND p.user_id IN (SELECT followee_id FROM community_follows WHERE follower_id=%s) "
        args.append(g.uid)
    elif scope == "mine":
        where += "AND p.user_id=%s "
        args.append(g.uid)
    order = "likes DESC, p.id DESC" if request.args.get("sort") == "top" else "p.id DESC"
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    rows = db.query(POST_SQL + where + f"ORDER BY {order} LIMIT {PAGE + 1} OFFSET {(page - 1) * PAGE}", args)
    return ok({"items": [_shape(r) for r in rows[:PAGE]], "page": page, "has_more": len(rows) > PAGE})


@bp.get("/posts/<int:pid>")
@login_required
def detail(pid):
    post = _post_or_404(pid)
    post["recipe"] = load_recipe(post["recipe_id"], post["user_id"])   # visible because the author published it
    post["comment_list"] = [dict(c, is_mine=c["user_id"] == g.uid) for c in db.query(
        "SELECT c.id, c.user_id, c.body, c.created_at, u.name AS author FROM community_comments c JOIN users u ON u.id=c.user_id "
        "WHERE c.post_id=%s ORDER BY c.id", (pid,))]
    return ok(post)


@bp.get("/posts/<int:pid>/photo")
@login_required
def photo(pid):
    row = db.query("SELECT photo FROM community_posts WHERE id=%s AND hidden=0 AND photo IS NOT NULL", (pid,), one=True)
    if not row:
        raise ApiError(404, "No photo.")
    media, b64 = vision.decode_data_url(row["photo"])
    import base64
    return Response(base64.b64decode(b64), mimetype=media, headers={"Cache-Control": "private, max-age=3600"})


@bp.delete("/posts/<int:pid>")
@login_required
def delete_post(pid):
    if not db.query("SELECT id FROM community_posts WHERE id=%s AND user_id=%s", (pid, g.uid), one=True):
        raise ApiError(404, "Post not found.")
    db.execute("DELETE FROM community_posts WHERE id=%s AND user_id=%s", (pid, g.uid))
    return ok({"deleted": pid})


@bp.post("/posts/<int:pid>/like")
@login_required
def like(pid):
    _post_or_404(pid)
    row = db.query("SELECT id FROM community_likes WHERE post_id=%s AND user_id=%s", (pid, g.uid), one=True)
    if row:
        db.execute("DELETE FROM community_likes WHERE id=%s", (row["id"],))
    else:
        db.execute("INSERT INTO community_likes (post_id, user_id) VALUES (%s,%s)", (pid, g.uid))
    n = db.query("SELECT COUNT(*) AS c FROM community_likes WHERE post_id=%s", (pid,), one=True)["c"]
    return ok({"liked": not row, "likes": int(n)})


@bp.post("/posts/<int:pid>/rate")
@login_required
def rate(pid):
    post = _post_or_404(pid)
    if post["user_id"] == g.uid:
        raise ApiError(400, "You can't rate your own recipe.")
    stars = v_int(get_json(), "stars", required=True, minimum=1, maximum=5, label="Rating")
    row = db.query("SELECT id FROM community_ratings WHERE post_id=%s AND user_id=%s", (pid, g.uid), one=True)
    if row:
        db.execute("UPDATE community_ratings SET stars=%s WHERE id=%s", (stars, row["id"]))
    else:
        db.execute("INSERT INTO community_ratings (post_id, user_id, stars) VALUES (%s,%s,%s)", (pid, g.uid, stars))
    r = db.query("SELECT AVG(stars) AS a, COUNT(*) AS c FROM community_ratings WHERE post_id=%s", (pid,), one=True)
    return ok({"my_rating": stars, "avg_rating": round(float(r["a"]), 1), "rating_count": int(r["c"])})


@bp.post("/posts/<int:pid>/comments")
@login_required
def add_comment(pid):
    _post_or_404(pid)
    body = v_str(get_json(), "body", required=True, max_len=600, label="Comment")
    cid = db.execute("INSERT INTO community_comments (post_id, user_id, body) VALUES (%s,%s,%s)", (pid, g.uid, body))
    return ok({"id": cid, "body": body}, 201)


@bp.delete("/comments/<int:cid>")
@login_required
def delete_comment(cid):
    c = db.query("SELECT c.id, c.user_id, p.user_id AS post_owner FROM community_comments c JOIN community_posts p ON p.id=c.post_id WHERE c.id=%s", (cid,), one=True)
    if not c or g.uid not in (c["user_id"], c["post_owner"]):
        raise ApiError(404, "Comment not found.")
    db.execute("DELETE FROM community_comments WHERE id=%s", (cid,))
    return ok({"deleted": cid})


@bp.post("/posts/<int:pid>/report")
@login_required
def report(pid):
    post = _post_or_404(pid)
    if post["user_id"] == g.uid:
        raise ApiError(400, "You can't report your own post.")
    if db.query("SELECT id FROM community_reports WHERE post_id=%s AND user_id=%s", (pid, g.uid), one=True):
        raise ApiError(409, "You already reported this post.")
    db.execute("INSERT INTO community_reports (post_id, user_id, reason) VALUES (%s,%s,%s)", (pid, g.uid, v_str(get_json(), "reason", max_len=200)))
    n = db.query("SELECT COUNT(*) AS c FROM community_reports WHERE post_id=%s", (pid,), one=True)["c"]
    if int(n) >= AUTO_HIDE_REPORTS:    # hidden from everyone until a person reviews it
        db.execute("UPDATE community_posts SET hidden=1 WHERE id=%s", (pid,))
    return ok({"reported": True})


@bp.post("/users/<int:uid>/follow")
@login_required
def follow(uid):
    if uid == g.uid:
        raise ApiError(400, "You can't follow yourself.")
    if not db.query("SELECT id FROM users WHERE id=%s", (uid,), one=True):
        raise ApiError(404, "Cook not found.")
    row = db.query("SELECT id FROM community_follows WHERE follower_id=%s AND followee_id=%s", (g.uid, uid), one=True)
    if row:
        db.execute("DELETE FROM community_follows WHERE id=%s", (row["id"],))
    else:
        db.execute("INSERT INTO community_follows (follower_id, followee_id) VALUES (%s,%s)", (g.uid, uid))
    return ok({"following": not row})


@bp.post("/posts/<int:pid>/save")
@login_required
def save_to_mine(pid):
    """Copy a published recipe into the caller's own collection."""
    post = _post_or_404(pid)
    r = load_recipe(post["recipe_id"], post["user_id"])
    if not r:
        raise ApiError(404, "Recipe not found.")
    payload = {k: r[k] for k in ("name", "description", "cuisine", "region", "diet_type", "meal_type", "prep_time", "cook_time", "base_servings", "steps", "serving_suggestions", "image_url")}
    payload["tips"] = ("Saved from the community. " + (r.get("tips") or ""))[:600]
    payload["ingredients"] = [{"name": i["name"], "quantity": float(i["quantity"]), "unit": i["unit"], "note": i.get("note") or ""} for i in r["ingredients"]]
    return ok({"id": save_recipe(g.uid, clean_recipe_payload(payload))}, 201)
