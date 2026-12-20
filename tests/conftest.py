import os
import sys
import uuid
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("APP_ENV", "testing")
from app import create_app, seed, db  # noqa: E402


def _db_cfg():
    url = os.getenv("TEST_DATABASE_URL")
    if url:  # e.g. postgresql://rw:rwpass@127.0.0.1/recipewise_pgtest
        from urllib.parse import urlparse
        u = urlparse(url)
        return dict(engine="postgres" if u.scheme.startswith("postgres") else "mysql", host=u.hostname, port=u.port or 5432,
                    user=u.username, password=u.password or "", database=u.path.lstrip("/"), ssl=False)
    return dict(engine="mysql", host=os.getenv("TEST_DB_HOST", "localhost"), port=int(os.getenv("TEST_DB_PORT", "3306")),
                user=os.getenv("TEST_DB_USER", "rw"), password=os.getenv("TEST_DB_PASSWORD", "rwpass"),
                database=os.getenv("TEST_DB_NAME", "recipewise_test"), ssl=False)


@pytest.fixture(scope="session")
def app():
    a = create_app({"DB": _db_cfg(), "TESTING": True, "SECRET_KEY": "test-secret", "SHOW_RESET_LINK": True,
                    "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "AI_PROVIDER": ""})
    with a.app_context():
        seed.init_schema()
        seed.seed_catalogue()
    return a


class Client:
    def __init__(self, app):
        self.c = app.test_client()

    def _r(self, method, url, body=None):
        kw = {"headers": {"X-Requested-With": "RecipeWise"}}
        if body is not None:
            kw["json"] = body
        r = getattr(self.c, method)(url, **kw)
        return r.status_code, (r.get_json(silent=True) or {})

    def get(self, u): return self._r("get", u)
    def post(self, u, b=None): return self._r("post", u, {} if b is None else b)
    def put(self, u, b=None): return self._r("put", u, {} if b is None else b)
    def patch(self, u, b=None): return self._r("patch", u, {} if b is None else b)
    def delete(self, u, b=None): return self._r("delete", u, b)


@pytest.fixture()
def client(app):
    return Client(app)


@pytest.fixture()
def user(app):
    """A freshly registered, logged-in client."""
    c = Client(app)
    email = f"t{uuid.uuid4().hex[:10]}@example.com"
    st, body = c.post("/api/auth/register", {"name": "Test Cook", "email": email, "password": "Passw0rdTest"})
    assert st == 201, body
    c.email = email
    c.id = body["data"]["id"]
    return c
