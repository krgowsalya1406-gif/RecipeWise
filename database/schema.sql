-- RecipeWise AI - MySQL schema (MySQL 8 / MariaDB 10.5+). Safe to re-run: uses IF NOT EXISTS.
CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(190) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  name VARCHAR(100) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login TIMESTAMP NULL DEFAULT NULL,
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS password_resets (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  token_hash CHAR(64) NOT NULL,
  expires_at DATETIME NOT NULL,
  used TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_reset_token (token_hash),
  KEY idx_reset_user (user_id),
  CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS user_profiles (
  user_id INT UNSIGNED PRIMARY KEY,
  bio VARCHAR(500) NOT NULL DEFAULT '',
  phone VARCHAR(30) NOT NULL DEFAULT '',
  region VARCHAR(80) NOT NULL DEFAULT '',
  household_size TINYINT UNSIGNED NOT NULL DEFAULT 2,
  avatar_emoji VARCHAR(8) NOT NULL DEFAULT '🧑‍🍳',
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_profile_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS user_preferences (
  user_id INT UNSIGNED PRIMARY KEY,
  diet ENUM('any','vegetarian','non-vegetarian','vegan') NOT NULL DEFAULT 'any',
  cuisines VARCHAR(255) NOT NULL DEFAULT '',
  allergies VARCHAR(255) NOT NULL DEFAULT '',
  disliked VARCHAR(255) NOT NULL DEFAULT '',
  spice_level ENUM('mild','medium','hot') NOT NULL DEFAULT 'medium',
  calorie_target INT UNSIGNED NOT NULL DEFAULT 2000,
  protein_target INT UNSIGNED NOT NULL DEFAULT 75,
  carbs_target INT UNSIGNED NOT NULL DEFAULT 250,
  fat_target INT UNSIGNED NOT NULL DEFAULT 65,
  weekly_budget DECIMAL(10,2) NOT NULL DEFAULT 3000,
  currency VARCHAR(4) NOT NULL DEFAULT '₹',
  unit_system ENUM('metric','us') NOT NULL DEFAULT 'metric',
  CONSTRAINT fk_pref_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ingredients (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  kcal DECIMAL(7,2) NOT NULL DEFAULT 0,        -- per 100 g
  protein DECIMAL(6,2) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,2) NOT NULL DEFAULT 0,
  fat DECIMAL(6,2) NOT NULL DEFAULT 0,
  price DECIMAL(10,2) NOT NULL DEFAULT 0,      -- approximate price per price_unit
  price_unit ENUM('kg','l','piece') NOT NULL DEFAULT 'kg',
  grams_per_piece DECIMAL(8,2) NOT NULL DEFAULT 50,
  density DECIMAL(5,2) NOT NULL DEFAULT 1.00,  -- g per ml
  UNIQUE KEY uq_ingredient_name (name),
  KEY idx_ingredient_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS recipes (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NULL,                    -- NULL = built-in catalogue recipe
  name VARCHAR(160) NOT NULL,
  description VARCHAR(600) NOT NULL DEFAULT '',
  cuisine VARCHAR(40) NOT NULL DEFAULT 'Indian',
  region VARCHAR(60) NOT NULL DEFAULT '',
  diet_type ENUM('vegetarian','non-vegetarian','vegan') NOT NULL DEFAULT 'vegetarian',
  meal_type ENUM('Breakfast','Lunch','Dinner','Snacks','Dessert') NOT NULL DEFAULT 'Lunch',
  prep_time SMALLINT UNSIGNED NOT NULL DEFAULT 10,
  cook_time SMALLINT UNSIGNED NOT NULL DEFAULT 20,
  total_time SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  difficulty ENUM('Easy','Medium','Hard') NOT NULL DEFAULT 'Easy',
  base_servings TINYINT UNSIGNED NOT NULL DEFAULT 2,
  steps JSON NOT NULL,
  tips VARCHAR(600) NOT NULL DEFAULT '',
  serving_suggestions VARCHAR(400) NOT NULL DEFAULT '',
  image_url VARCHAR(500) NOT NULL DEFAULT '',
  cost_per_serving DECIMAL(10,2) NOT NULL DEFAULT 0,
  is_ai_generated TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_recipes_user (user_id),
  KEY idx_recipes_filter (cuisine, meal_type, diet_type),
  KEY idx_recipes_time (total_time),
  KEY idx_recipes_region (region),
  FULLTEXT KEY ft_recipes_name (name, description),
  CONSTRAINT fk_recipe_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS recipe_ingredients (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  recipe_id INT UNSIGNED NOT NULL,
  ingredient_id INT UNSIGNED NOT NULL,
  quantity DECIMAL(10,3) NOT NULL,
  unit VARCHAR(20) NOT NULL DEFAULT 'g',
  note VARCHAR(120) NOT NULL DEFAULT '',
  sort_order SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  KEY idx_ri_recipe (recipe_id),
  KEY idx_ri_ingredient (ingredient_id),
  CONSTRAINT fk_ri_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
  CONSTRAINT fk_ri_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS nutrition_details (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  recipe_id INT UNSIGNED NOT NULL,              -- values are PER SERVING
  calories DECIMAL(7,1) NOT NULL DEFAULT 0,
  protein DECIMAL(6,1) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,1) NOT NULL DEFAULT 0,
  fat DECIMAL(6,1) NOT NULL DEFAULT 0,
  fiber DECIMAL(6,1) NOT NULL DEFAULT 0,
  UNIQUE KEY uq_nutrition_recipe (recipe_id),
  CONSTRAINT fk_nutrition_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS favourites (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  recipe_id INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_fav (user_id, recipe_id),
  KEY idx_fav_recipe (recipe_id),
  CONSTRAINT fk_fav_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_fav_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS pantry_items (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  quantity DECIMAL(10,2) NOT NULL DEFAULT 1,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  min_quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
  expiry_date DATE NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_pantry_user (user_id),
  KEY idx_pantry_expiry (user_id, expiry_date),
  CONSTRAINT fk_pantry_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS meal_plans (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  name VARCHAR(120) NOT NULL,
  week_start DATE NOT NULL,
  diet VARCHAR(20) NOT NULL DEFAULT 'any',
  calorie_target INT UNSIGNED NOT NULL DEFAULT 2000,
  weekly_budget DECIMAL(10,2) NOT NULL DEFAULT 0,
  generated_by VARCHAR(20) NOT NULL DEFAULT 'rules',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_plan_user (user_id, week_start),
  CONSTRAINT fk_plan_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS meal_plan_items (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  plan_id INT UNSIGNED NOT NULL,
  day_index TINYINT UNSIGNED NOT NULL,
  meal_type ENUM('Breakfast','Lunch','Dinner','Snacks') NOT NULL,
  recipe_id INT UNSIGNED NULL,
  servings DECIMAL(5,2) NOT NULL DEFAULT 1,
  KEY idx_mpi_plan (plan_id, day_index),
  KEY idx_mpi_recipe (recipe_id),
  CONSTRAINT fk_mpi_plan FOREIGN KEY (plan_id) REFERENCES meal_plans(id) ON DELETE CASCADE,
  CONSTRAINT fk_mpi_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS shopping_lists (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  name VARCHAR(120) NOT NULL,
  meal_plan_id INT UNSIGNED NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_list_user (user_id),
  CONSTRAINT fk_list_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_list_plan FOREIGN KEY (meal_plan_id) REFERENCES meal_plans(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS shopping_list_items (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  list_id INT UNSIGNED NOT NULL,
  name VARCHAR(120) NOT NULL,
  quantity DECIMAL(10,2) NOT NULL DEFAULT 1,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  est_price DECIMAL(10,2) NOT NULL DEFAULT 0,
  purchased TINYINT(1) NOT NULL DEFAULT 0,
  KEY idx_sli_list (list_id),
  CONSTRAINT fk_sli_list FOREIGN KEY (list_id) REFERENCES shopping_lists(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Viewed / cooked history (powers "recently viewed" and taste profile)
CREATE TABLE IF NOT EXISTS cooking_history (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  recipe_id INT UNSIGNED NOT NULL,
  action ENUM('viewed','cooked') NOT NULL DEFAULT 'viewed',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_hist_user (user_id, action, created_at),
  KEY idx_hist_recipe (recipe_id),
  CONSTRAINT fk_hist_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_hist_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- What the user actually ate (powers the Nutrition Tracker)
CREATE TABLE IF NOT EXISTS nutrition_logs (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  recipe_id INT UNSIGNED NULL,
  food_name VARCHAR(160) NOT NULL,
  meal_type ENUM('Breakfast','Lunch','Dinner','Snacks') NOT NULL DEFAULT 'Lunch',
  servings DECIMAL(5,2) NOT NULL DEFAULT 1,
  calories DECIMAL(7,1) NOT NULL DEFAULT 0,
  protein DECIMAL(6,1) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,1) NOT NULL DEFAULT 0,
  fat DECIMAL(6,1) NOT NULL DEFAULT 0,
  log_date DATE NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_nlog_user_date (user_id, log_date),
  CONSTRAINT fk_nlog_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_nlog_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS food_log (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL,
  name VARCHAR(120) NOT NULL,
  quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  outcome VARCHAR(10) NOT NULL,
  est_value DECIMAL(10,2) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_foodlog_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
