# 🍳 RecipeWise AI – Your Intelligent Cooking Companion

A full-stack cooking assistant: AI recipe generation, smart portion scaling, pantry tracking with expiry alerts,
weekly meal planning, nutrition tracking, grocery lists and a cooking assistant with timers and text-to-speech.

**Stack:** HTML5 / CSS3 / vanilla JS + Bootstrap 5 + Chart.js · Python Flask REST API · MySQL (`recipewise_ai`) or PostgreSQL · Anthropic or OpenAI-compatible LLM API (optional).

## Honest AI behaviour

* Set `ANTHROPIC_API_KEY` **or** `OPENAI_API_KEY` and AI features call the real API.
* With no key, every AI feature still works through a rule-based engine and the UI labels the result
  **"Fallback mode (not AI)"**. Nothing rule-based is ever presented as AI.
* AI meal plans may only pick recipes that exist in the catalogue (IDs are validated server-side).
* Nutrition and cost figures are *estimates* computed from per-ingredient data (prices in INR by default).

## Features

Auth (register/login/logout, forgot/reset password, profile) · Dashboard · Portion Calculator (fractions, unit conversion,
cost/serving, guest-count helper) · AI Recipe Generator (from ingredients, Leftover Magic, Budget Chef, zero-waste) ·
Recipe Explorer (search, filters, regional discovery, favourites, personal recipe CRUD, What's-in-my-Fridge, For You) ·
Smart Pantry (expiry/low-stock alerts, recommendations) · Weekly Meal Planner (7 days, calories, budget, replace meals) ·
Nutrition Tracker (Chart.js) · Grocery Lists (from plans/recipes, pantry-aware, move bought items to pantry) ·
Cooking Assistant (chat, ingredient swaps, timers, voice read-aloud) · Taste profile, difficulty analysis, ingredient swaps.

## Project layout

```
app/            Flask app (routes/, services/, seed_data.py, config.py)
database/       schema.sql (16 tables)
scripts/        init_db.py
static/ templates/   frontend (Bootstrap + Chart.js are vendored locally)
tests/          pytest suite (29 tests, real MySQL)
wsgi.py  Procfile  render.yaml  requirements.txt  .env.example
```

## Local installation

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # edit DB_* and SECRET_KEY

# create the database (needs a MySQL user allowed to CREATE DATABASE)
python scripts/init_db.py --create-database           # creates schema + seeds 97 ingredients / 38 recipes
flask --app wsgi run                                  # http://127.0.0.1:5000
```

`AUTO_INIT_DB=true` makes the app create/seed tables on startup (idempotent). `python scripts/init_db.py --reseed` re-runs seeding.

## Enable real AI

Put `ANTHROPIC_API_KEY=...` (default model `claude-sonnet-5-5`) or `OPENAI_API_KEY=...` (default `gpt-4o-mini`) in `.env`.
Optional: `AI_PROVIDER`, `AI_MODEL`, `OPENAI_BASE_URL`. Keys are read server-side only. The Settings page shows which mode is active.

## Testing

```bash
# needs a MySQL/MariaDB user that can create `recipewise_test`
export TEST_DB_USER=rw TEST_DB_PASSWORD=rwpass     # defaults used by tests/conftest.py
pytest tests -q
```

The suite covers auth, validation, CSRF header guard, password reset, per-user data isolation, SQL-injection strings,
catalogue filters, favourites, portion maths, pantry, planner (including a mocked LLM plan), nutrition, grocery, AI
fallback labelling, mocked Anthropic/OpenAI HTTP paths and persistence. The UI was also exercised end-to-end in headless Chrome
(59 browser checks across all 12 modules, mobile layout included).

## Security notes

Passwords hashed (Werkzeug); signed HttpOnly SameSite cookies (Secure in production); parameterised SQL everywhere;
state-changing `/api/*` calls require an `X-Requested-With` header; every row is scoped to the logged-in user;
reset tokens are stored hashed, single-use, 1-hour expiry; API keys never reach the browser.
Login throttling is **in-memory per worker** – use a shared store (e.g. Redis) if you scale out.
`SHOW_RESET_LINK=true` displays reset links on screen when SMTP is not configured: **demo only – disable it in production and configure SMTP.**

## GitHub

```bash
git init && git add . && git commit -m "RecipeWise AI"
git branch -M main
git remote add origin https://github.com/<you>/recipewise-ai.git
git push -u origin main
```
`.env` is git-ignored – never commit secrets.

## Deploy on Render

The app runs on **MySQL/MariaDB or PostgreSQL** (chosen from the `DATABASE_URL` scheme: `mysql://` or `postgresql://`). On Render the easiest option is a Render Postgres database; both engines pass the full test suite (`TEST_DATABASE_URL=postgresql://... pytest`). Alternatively use an external MySQL (Aiven, TiDB Cloud, Railway, etc.).

1. Create the MySQL database and copy its connection URL: `mysql://user:pass@host:port/recipewise_ai`.
2. In Render: **New → Blueprint** (uses `render.yaml`) or **New → Web Service** with
   build `pip install -r requirements.txt`, start `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2`.
3. Environment variables: `APP_ENV=production`, `SECRET_KEY` (random), `DATABASE_URL`, `DB_SSL=true`, `AUTO_INIT_DB=true`,
   `SHOW_RESET_LINK=false`, SMTP settings, and optionally `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`, `PUBLIC_URL=https://<your-app>.onrender.com`.
4. Deploy; health check is `/healthz`. First boot creates the schema and seeds the catalogue.

## Known limitations

* Recipe photos are Unsplash hot-links and fonts come from Google Fonts; both degrade gracefully (gradient/emoji, system fonts) if blocked.
* Nutrition/cost values are approximations. Voice commands depend on browser Web Speech API support.
