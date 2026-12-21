# 🍳 RecipeWise AI
### Your Kitchen. Your Ingredients. Your Intelligence.

<p align="center">
  <img src="https://img.shields.io/badge/AI-Powered-FF8C32?style=for-the-badge&logo=openai&logoColor=white" />
  <img src="https://img.shields.io/badge/Smart-Cooking-1B8A65?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Project-RecipeWise-F4C95D?style=for-the-badge" />
</p>

<p align="center">
  <b>Don't ask what to cook. Ask what your kitchen can create.</b>
</p>

<p align="center">
  An intelligent culinary ecosystem that transforms forgotten ingredients into delicious possibilities, everyday budgets into smarter meal plans, and cooking decisions into personalized experiences.
</p>

---

## 🥑 The Idea Behind RecipeWise

Imagine opening your refrigerator and finding only a few random ingredients.

Instead of searching endlessly for recipes, RecipeWise AI understands what you already have and helps you discover what you can create.

It goes beyond traditional recipe websites.

It brings together ingredient intelligence, AI-powered recipe discovery, budget-conscious meal planning, pantry organization and nutritional awareness in one connected platform.

**The mission is simple: Make every ingredient count.**

## ✨ Explore the Intelligence

| Feature | What makes it special |
|---|---|
| 🧠 Ingredient-to-Recipe AI | Turn available ingredients into creative recipe suggestions. |
| 🪄 Smart Recipe Discovery | Discover meals based on ingredients and preferences. |
| 💸 Budget-to-Meal Intelligence | Build weekly meal plans around your spending limit. |
| 🧺 Digital Pantry | Keep track of what is available in your kitchen. |
| 🥗 Nutrition Insights | Understand the nutritional value of your meals. |
| 🛍️ Intelligent Grocery Planner | Organize shopping requirements around planned meals. |
| 📅 Weekly Meal Architect | Plan breakfast, lunch, dinner and snacks. |
| 👤 Personal Cooking Space | Maintain an individual cooking experience through user accounts. |

## 🚀 What Makes RecipeWise Different?

### 01. Cook With What You Have
No unnecessary grocery trips. Start with your available ingredients and explore possible meals.

### 02. Your Budget Becomes Your Cooking Guide
Set a spending limit and organize meals around your budget.

### 03. Reduce Food Waste, One Meal at a Time
Give unused ingredients another purpose through creative recipe suggestions.

### 04. A Kitchen That Understands Your Preferences
Build a personalized cooking experience around food preferences and meal choices.

### 05. More Than a Recipe Collection
RecipeWise connects recipe discovery, pantry organization, nutrition and meal planning into one experience.

## 🔄 How RecipeWise Works

```text
       YOUR KITCHEN
            |
            v
    Add Available Ingredients
            |
            v
    AI INGREDIENT ANALYSIS
            |
            v
     Smart Recipe Discovery
            |
       +----+----+
       |         |
       v         v
   Meal Plan   Nutrition
       |         |
       +----+----+
            |
            v
     Smart Grocery List
            |
            v
     SMARTER COOKING
```

## 🎨 Designed for Everyday Cooking

RecipeWise aims to deliver a clean, modern and welcoming cooking experience.

- Elegant and food-inspired interface.
- Easy-to-understand navigation.
- Organized cooking dashboard.
- Responsive layouts.
- Clear recipe and nutrition presentation.

## 🧰 Technology Behind the Experience

The actual technologies used in this repository should be listed here.

- **Frontend:** Add your actual frontend framework or technologies.
- **Backend:** Add your actual backend framework.
- **Database:** Add your actual database.
- **AI Engine:** Add your actual AI provider or integration.
- **Deployment:** Vercel.

## 🌍 Real-World Impact

RecipeWise is built around four meaningful goals:

- **Food Sustainability:** Encourage better ingredient utilization.
- **Financial Awareness:** Support budget-conscious cooking.
- **Healthy Living:** Make nutritional information easier to understand.
- **Smart Living:** Simplify everyday kitchen decisions.

## 🔮 The Future of RecipeWise

The vision is to evolve RecipeWise into a more intelligent kitchen companion.

- 📷 Visual ingredient recognition using food images.
- 🎙️ Voice-assisted cooking instructions.
- ⏰ Ingredient expiry predictions and reminders.
- 🌱 Personalized sustainable meal recommendations.
- 🌏 Regional cuisine discovery.
- 📈 Weekly food consumption and spending insights.
- 🧑‍🍳 Step-by-step interactive cooking assistant.

## 🌐 Experience RecipeWise

**Live Application:** https://recipewise-app.vercel.app/

**Source Code:** https://github.com/krgowsalya1406-gif/RecipeWise

## 👩‍💻 Created By

**Gowsalya K.R.**

Computer Science & Engineering Student | Web Developer | AI/ML Enthusiast

[GitHub](https://github.com/krgowsalya1406-gif)

---

<p align="center">
  <h3>🍽️ Every Ingredient Has a Possibility.</h3>
  <b>RecipeWise AI — Think Smart. Cook Smart. Live Smart.</b>
</p>


## 2.0 additions (branch `recipewise-2-upgrade`)

| Feature | Where | Needs AI key? |
|---|---|---|
| AI Fridge Scanner (photo -> editable ingredient list -> pantry / recipe) | `/app#/fridge` | Yes (vision-capable model) |
| Receipt Scanner + monthly grocery spending report | `/app#/receipts` | Scan: yes. Manual entry: no |
| Recipe Importer (schema.org/Recipe pages; video links are refused) | `/app#/importer` | No |
| Family Profiles + meals that fit everyone's diet/allergies | `/app#/family` | No |
| Regional Cuisine browser | `/app#/regional` | No |
| Food Waste & Savings dashboard (logs what happens to pantry items) | `/app#/waste` | No |

Photo features never return placeholder results: with no `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` they answer with a clear "needs an AI key" message.
New tables live in `database/schema_v2.sql` / `schema_v2_pg.sql` and are created automatically at startup when `AUTO_INIT_DB=true`.
Tests: `tests/test_v2_unit.py` (no database) and `tests/test_v2_api.py` (needs the test database like `test_api.py`).

- **Cooking Ideas** (`/app#/ideas`): emergency few-ingredient recipes, mood and festival suggestions (simple labelled rules over the catalogue, not AI) and a per-recipe cost saver with ingredient alternatives.
