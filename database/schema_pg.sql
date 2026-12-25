-- RecipeWise AI - PostgreSQL schema. Safe to re-run (IF NOT EXISTS). Mirrors database/schema.sql (MySQL).

CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY,
  email VARCHAR(190) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  name VARCHAR(100) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login TIMESTAMP NULL,
  CONSTRAINT uq_users_email UNIQUE (email)
);

CREATE TABLE IF NOT EXISTS password_resets (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  token_hash CHAR(64) NOT NULL,
  expires_at TIMESTAMP NOT NULL,
  used SMALLINT NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_reset_token UNIQUE (token_hash),
  CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_reset_user ON password_resets (user_id);

CREATE TABLE IF NOT EXISTS user_profiles (
  user_id INT PRIMARY KEY,
  bio VARCHAR(500) NOT NULL DEFAULT '',
  phone VARCHAR(30) NOT NULL DEFAULT '',
  region VARCHAR(80) NOT NULL DEFAULT '',
  household_size SMALLINT NOT NULL DEFAULT 2,
  avatar_emoji VARCHAR(8) NOT NULL DEFAULT '🧑‍🍳',
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_profile_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_preferences (
  user_id INT PRIMARY KEY,
  diet VARCHAR(20) NOT NULL DEFAULT 'any',
  cuisines VARCHAR(255) NOT NULL DEFAULT '',
  allergies VARCHAR(255) NOT NULL DEFAULT '',
  disliked VARCHAR(255) NOT NULL DEFAULT '',
  spice_level VARCHAR(20) NOT NULL DEFAULT 'medium',
  calorie_target INT NOT NULL DEFAULT 2000,
  protein_target INT NOT NULL DEFAULT 75,
  carbs_target INT NOT NULL DEFAULT 250,
  fat_target INT NOT NULL DEFAULT 65,
  weekly_budget DECIMAL(10,2) NOT NULL DEFAULT 3000,
  currency VARCHAR(4) NOT NULL DEFAULT '₹',
  unit_system VARCHAR(20) NOT NULL DEFAULT 'metric',
  CONSTRAINT fk_pref_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ingredients (
  id SERIAL PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  kcal DECIMAL(7,2) NOT NULL DEFAULT 0,        -- per 100 g
  protein DECIMAL(6,2) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,2) NOT NULL DEFAULT 0,
  fat DECIMAL(6,2) NOT NULL DEFAULT 0,
  price DECIMAL(10,2) NOT NULL DEFAULT 0,      -- approximate price per price_unit
  price_unit VARCHAR(20) NOT NULL DEFAULT 'kg',
  grams_per_piece DECIMAL(8,2) NOT NULL DEFAULT 50,
  density DECIMAL(5,2) NOT NULL DEFAULT 1.00,  -- g per ml
  CONSTRAINT uq_ingredient_name UNIQUE (name)
);
CREATE INDEX IF NOT EXISTS idx_ingredient_category ON ingredients (category);

CREATE TABLE IF NOT EXISTS recipes (
  id SERIAL PRIMARY KEY,
  user_id INT NULL,                    -- NULL = built-in catalogue recipe
  name VARCHAR(160) NOT NULL,
  description VARCHAR(600) NOT NULL DEFAULT '',
  cuisine VARCHAR(40) NOT NULL DEFAULT 'Indian',
  region VARCHAR(60) NOT NULL DEFAULT '',
  diet_type VARCHAR(20) NOT NULL DEFAULT 'vegetarian',
  meal_type VARCHAR(20) NOT NULL DEFAULT 'Lunch',
  prep_time SMALLINT NOT NULL DEFAULT 10,
  cook_time SMALLINT NOT NULL DEFAULT 20,
  total_time SMALLINT NOT NULL DEFAULT 30,
  difficulty VARCHAR(20) NOT NULL DEFAULT 'Easy',
  base_servings SMALLINT NOT NULL DEFAULT 2,
  steps JSON NOT NULL,
  tips VARCHAR(600) NOT NULL DEFAULT '',
  serving_suggestions VARCHAR(400) NOT NULL DEFAULT '',
  image_url VARCHAR(500) NOT NULL DEFAULT '',
  cost_per_serving DECIMAL(10,2) NOT NULL DEFAULT 0,
  is_ai_generated SMALLINT NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_recipe_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_recipes_user ON recipes (user_id);
CREATE INDEX IF NOT EXISTS idx_recipes_filter ON recipes (cuisine, meal_type, diet_type);
CREATE INDEX IF NOT EXISTS idx_recipes_time ON recipes (total_time);
CREATE INDEX IF NOT EXISTS idx_recipes_region ON recipes (region);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
  id SERIAL PRIMARY KEY,
  recipe_id INT NOT NULL,
  ingredient_id INT NOT NULL,
  quantity DECIMAL(10,3) NOT NULL,
  unit VARCHAR(20) NOT NULL DEFAULT 'g',
  note VARCHAR(120) NOT NULL DEFAULT '',
  sort_order SMALLINT NOT NULL DEFAULT 0,
  CONSTRAINT fk_ri_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
  CONSTRAINT fk_ri_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_ri_recipe ON recipe_ingredients (recipe_id);
CREATE INDEX IF NOT EXISTS idx_ri_ingredient ON recipe_ingredients (ingredient_id);

CREATE TABLE IF NOT EXISTS nutrition_details (
  id SERIAL PRIMARY KEY,
  recipe_id INT NOT NULL,              -- values are PER SERVING
  calories DECIMAL(7,1) NOT NULL DEFAULT 0,
  protein DECIMAL(6,1) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,1) NOT NULL DEFAULT 0,
  fat DECIMAL(6,1) NOT NULL DEFAULT 0,
  fiber DECIMAL(6,1) NOT NULL DEFAULT 0,
  CONSTRAINT uq_nutrition_recipe UNIQUE (recipe_id),
  CONSTRAINT fk_nutrition_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS favourites (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  recipe_id INT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_fav UNIQUE (user_id, recipe_id),
  CONSTRAINT fk_fav_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_fav_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_fav_recipe ON favourites (recipe_id);

CREATE TABLE IF NOT EXISTS pantry_items (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  quantity DECIMAL(10,2) NOT NULL DEFAULT 1,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  min_quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
  expiry_date DATE NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_pantry_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_pantry_user ON pantry_items (user_id);
CREATE INDEX IF NOT EXISTS idx_pantry_expiry ON pantry_items (user_id, expiry_date);

CREATE TABLE IF NOT EXISTS meal_plans (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  name VARCHAR(120) NOT NULL,
  week_start DATE NOT NULL,
  diet VARCHAR(20) NOT NULL DEFAULT 'any',
  calorie_target INT NOT NULL DEFAULT 2000,
  weekly_budget DECIMAL(10,2) NOT NULL DEFAULT 0,
  generated_by VARCHAR(20) NOT NULL DEFAULT 'rules',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_plan_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_plan_user ON meal_plans (user_id, week_start);

CREATE TABLE IF NOT EXISTS meal_plan_items (
  id SERIAL PRIMARY KEY,
  plan_id INT NOT NULL,
  day_index SMALLINT NOT NULL,
  meal_type VARCHAR(20) NOT NULL,
  recipe_id INT NULL,
  servings DECIMAL(5,2) NOT NULL DEFAULT 1,
  CONSTRAINT fk_mpi_plan FOREIGN KEY (plan_id) REFERENCES meal_plans(id) ON DELETE CASCADE,
  CONSTRAINT fk_mpi_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_mpi_plan ON meal_plan_items (plan_id, day_index);
CREATE INDEX IF NOT EXISTS idx_mpi_recipe ON meal_plan_items (recipe_id);

CREATE TABLE IF NOT EXISTS shopping_lists (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  name VARCHAR(120) NOT NULL,
  meal_plan_id INT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_list_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_list_plan FOREIGN KEY (meal_plan_id) REFERENCES meal_plans(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_list_user ON shopping_lists (user_id);

CREATE TABLE IF NOT EXISTS shopping_list_items (
  id SERIAL PRIMARY KEY,
  list_id INT NOT NULL,
  name VARCHAR(120) NOT NULL,
  quantity DECIMAL(10,2) NOT NULL DEFAULT 1,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  category VARCHAR(40) NOT NULL DEFAULT 'Other',
  est_price DECIMAL(10,2) NOT NULL DEFAULT 0,
  purchased SMALLINT NOT NULL DEFAULT 0,
  CONSTRAINT fk_sli_list FOREIGN KEY (list_id) REFERENCES shopping_lists(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sli_list ON shopping_list_items (list_id);

-- Viewed / cooked history (powers "recently viewed" and taste profile)
CREATE TABLE IF NOT EXISTS cooking_history (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  recipe_id INT NOT NULL,
  action VARCHAR(20) NOT NULL DEFAULT 'viewed',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_hist_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_hist_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_hist_user ON cooking_history (user_id, action, created_at);
CREATE INDEX IF NOT EXISTS idx_hist_recipe ON cooking_history (recipe_id);

-- What the user actually ate (powers the Nutrition Tracker)
CREATE TABLE IF NOT EXISTS nutrition_logs (
  id SERIAL PRIMARY KEY,
  user_id INT NOT NULL,
  recipe_id INT NULL,
  food_name VARCHAR(160) NOT NULL,
  meal_type VARCHAR(20) NOT NULL DEFAULT 'Lunch',
  servings DECIMAL(5,2) NOT NULL DEFAULT 1,
  calories DECIMAL(7,1) NOT NULL DEFAULT 0,
  protein DECIMAL(6,1) NOT NULL DEFAULT 0,
  carbs DECIMAL(6,1) NOT NULL DEFAULT 0,
  fat DECIMAL(6,1) NOT NULL DEFAULT 0,
  log_date DATE NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_nlog_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_nlog_recipe FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_nlog_user_date ON nutrition_logs (user_id, log_date);

CREATE TABLE IF NOT EXISTS food_log (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  name VARCHAR(120) NOT NULL,
  quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
  unit VARCHAR(20) NOT NULL DEFAULT 'piece',
  outcome VARCHAR(10) NOT NULL,
  est_value DECIMAL(10,2) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_foodlog_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
