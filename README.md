# 🍳 RecipeWise AI

### Your Intelligent Cooking Companion – Plan Smarter, Cook Better, Eat Healthier.

<p align="center">
  <img src="https://img.shields.io/badge/RecipeWise-AI-2E7D32?style=for-the-badge&logo=chef&logoColor=white" />
  <img src="https://img.shields.io/badge/Python-Flask-blue?style=for-the-badge&logo=python" />
  <img src="https://img.shields.io/badge/Database-MySQL-orange?style=for-the-badge&logo=mysql" />
  <img src="https://img.shields.io/badge/AI-Powered-purple?style=for-the-badge" />
</p>

---

## 🌿 About RecipeWise AI

**RecipeWise AI** is an intelligent, full-stack recipe and meal management platform designed to transform everyday cooking into a smarter, easier and healthier experience.

It combines AI-powered recipe generation, smart ingredient management, personalized meal planning, nutrition tracking and intelligent portion calculation in one platform.

Whether you want to discover new recipes, manage kitchen ingredients, reduce food waste or plan your weekly meals, RecipeWise AI makes cooking more convenient and intelligent.

## ✨ Key Features

### 🤖 AI Recipe Generator
- Generate personalized recipes using available ingredients.
- Discover recipes based on cuisine and dietary preferences.
- Get cooking instructions and ingredient suggestions.
- Explore creative meal combinations.

### ⚖️ Smart Portion Calculator
- Automatically adjust ingredient quantities.
- Calculate recipes for different serving sizes.
- Support fractional measurements.
- Convert common cooking units.

### 🥗 Smart Meal Planner
- Create personalized weekly meal plans.
- Organize breakfast, lunch, dinner and snacks.
- Plan meals according to dietary preferences.
- Generate grocery lists from meal plans.

### 🧺 Intelligent Kitchen Pantry
- Manage available kitchen ingredients.
- Track ingredient quantities.
- Monitor expiry dates.
- Receive low-stock and expiry alerts.
- Discover recipes using available ingredients.

### 📊 Nutrition Tracker
- Calculate estimated calories.
- Track protein, carbohydrates and fats.
- View nutritional information per serving.
- Monitor daily nutrition progress.

### 🛒 Smart Grocery List
- Automatically generate shopping lists.
- Organize grocery items by category.
- Update quantities.
- Track purchased items.
- Estimate shopping expenses.

### 👨‍🍳 AI Cooking Assistant
- Get instant cooking guidance.
- Discover ingredient substitutions.
- Generate recipes from leftovers.
- Follow step-by-step cooking instructions.
- Use voice-assisted cooking guidance.

## 🚀 Unique Innovations

| Feature | Description |
|---|---|
| Leftover Magic | Turn leftover ingredients into creative recipes. |
| Zero-Waste Kitchen | Reduce food waste using expiry-based suggestions. |
| Budget Chef AI | Plan meals according to your budget. |
| Smart Ingredient Swap | Find alternatives for unavailable ingredients. |
| Taste Profile AI | Discover recipes based on personal preferences. |
| Regional Food Discovery | Explore recipes from different Indian cuisines. |
| Portion Intelligence | Calculate quantities for different group sizes. |

## 🛠️ Technology Stack

**Frontend**
- HTML5
- CSS3
- JavaScript
- Bootstrap 5

**Backend**
- Python
- Flask
- REST APIs

**Database**
- MySQL

**Additional Tools**
- Chart.js
- AI API Integration
- Git & GitHub
- Render

## 📂 Project Structure

```text
RecipeWise-AI/
│
├── frontend/
│   ├── css/
│   ├── js/
│   ├── images/
│   └── pages/
│
├── backend/
│   ├── app.py
│   ├── routes/
│   ├── models/
│   ├── services/
│   └── config.py
│
├── database/
│   └── schema.sql
│
├── ai/
│   └── recipe_generator.py
│
├── tests/
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## ⚙️ Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/krgowsalya1406-gif/RecipeWise-AI.git
```

### 2. Navigate to the Project

```bash
cd RecipeWise-AI
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it:

```bash
# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file and configure:

```env
FLASK_SECRET_KEY=your_secret_key
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=recipewise_ai
AI_API_KEY=your_api_key
```

### 6. Set Up MySQL

Create the database:

```sql
CREATE DATABASE recipewise_ai;
```

Import the provided database schema.

### 7. Run the Application

```bash
python backend/app.py
```

Open your browser:

```text
http://localhost:5000
```

## 🔐 Security

- Secure password hashing.
- Protected user authentication.
- Validated user inputs.
- Secure database queries.
- Environment-based secret management.
- User-specific data protection.

## 🌍 Deployment

Deployment-ready architecture using:
- GitHub for version control.
- Render for application hosting.
- MySQL for persistent data storage.
- Environment variables for configuration.

## 🎯 Project Vision

Our vision is to make everyday cooking smarter through artificial intelligence, personalized recommendations and intelligent kitchen management.

**Cook Smart. Eat Better. Waste Less.**

---

## 👩‍💻 Developed By

**Gowsalya K.R.**

B.E. Computer Science & Engineering Student

GitHub: [@krgowsalya1406-gif](https://github.com/krgowsalya1406-gif)

---

<p align="center">
  ⭐ If you like RecipeWise AI, consider giving this repository a star!
</p>
