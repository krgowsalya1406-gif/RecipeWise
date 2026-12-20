CATEGORIES = ["Vegetables", "Fruits", "Grains & Cereals", "Pulses & Legumes", "Dairy & Eggs",
              "Meat & Seafood", "Spices & Herbs", "Oils & Condiments", "Nuts & Dry Fruits",
              "Bakery", "Snacks & Beverages", "Frozen", "Other"]
MEAL_TYPES = ["Breakfast", "Lunch", "Dinner", "Snacks", "Dessert"]
PLAN_MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]
CUISINES = ["Indian", "Chinese", "Italian", "Continental"]
DIETS = ["vegetarian", "non-vegetarian", "vegan"]
DIFFICULTIES = ["Easy", "Medium", "Hard"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
UNITS = ["g", "kg", "ml", "l", "tsp", "tbsp", "cup", "piece", "pinch", "oz", "lb", "fl_oz"]
# Share of the daily calorie target per meal in a plan
MEAL_SHARE = {"Breakfast": 0.25, "Lunch": 0.35, "Dinner": 0.30, "Snacks": 0.10}


def diets_allowed(diet):
    """Which recipe diet_types satisfy a requested diet."""
    if diet == "vegan":
        return ["vegan"]
    if diet == "vegetarian":
        return ["vegan", "vegetarian"]
    return ["vegan", "vegetarian", "non-vegetarian"]
