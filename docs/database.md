# RecipeHub — Database Structure

All tables are created by Django migrations from the models. Django ORM is the
only way the application talks to the database, so the schema works unchanged
on SQLite (development) and PostgreSQL (production).

## ER Diagram

```mermaid
erDiagram
    USER ||--o{ REVIEW : writes
    USER ||--o{ FAVORITE : saves
    CATEGORY ||--o{ RECIPE : groups
    RECIPE ||--o{ RECIPE_INGREDIENT : contains
    INGREDIENT ||--o{ RECIPE_INGREDIENT : "used in"
    RECIPE ||--o{ RECIPE_STEP : "has steps"
    RECIPE ||--o{ REVIEW : receives
    RECIPE ||--o{ FAVORITE : "saved as"

    USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password "hashed"
        bool is_staff
        datetime date_joined
    }
    CATEGORY {
        bigint id PK
        varchar name UK
        varchar slug UK
        varchar description
        varchar image
        smallint display_order
    }
    RECIPE {
        bigint id PK
        varchar title
        varchar slug UK
        text description
        bigint category_id FK
        varchar image "uploaded file"
        varchar image_url "external photo"
        smallint prep_time_minutes
        smallint cook_time_minutes
        smallint servings
        varchar difficulty "easy | medium | hard"
        decimal average_rating "0.00 - 5.00, cached"
        int rating_count "cached"
        datetime created_at
        datetime updated_at
    }
    INGREDIENT {
        bigint id PK
        varchar name UK "normalized lower case"
        bool is_staple
    }
    RECIPE_INGREDIENT {
        bigint id PK
        bigint recipe_id FK
        bigint ingredient_id FK
        decimal quantity "NULL = to taste"
        varchar unit
        varchar note
        bool is_optional
        smallint position
    }
    RECIPE_STEP {
        bigint id PK
        bigint recipe_id FK
        smallint order
        text instruction
    }
    REVIEW {
        bigint id PK
        bigint user_id FK
        bigint recipe_id FK
        smallint rating "1 - 5"
        text comment
        datetime created_at
        datetime updated_at
    }
    FAVORITE {
        bigint id PK
        bigint user_id FK
        bigint recipe_id FK
        datetime created_at
    }
```

## Tables

| Table (Django model) | App | Purpose |
|---|---|---|
| `users_user` (`User`) | users | Registered users (custom model extending Django's `AbstractUser`). |
| `recipes_category` (`Category`) | recipes | The six catalog categories. |
| `recipes_recipe` (`Recipe`) | recipes | Recipes and their metadata. |
| `ingredients_ingredient` (`Ingredient`) | ingredients | Shared ingredient dictionary. |
| `recipes_recipeingredient` (`RecipeIngredient`) | recipes | Link table Recipe ↔ Ingredient with quantity and unit. |
| `recipes_recipestep` (`RecipeStep`) | recipes | Numbered cooking instructions. |
| `reviews_review` (`Review`) | reviews | Ratings (1–5) and comments. |
| `users_favorite` (`Favorite`) | users | Link table User ↔ Recipe for saved recipes. |

## Relationships

| Type | Relationship | Implemented by |
|---|---|---|
| One-to-many | Category → Recipe | `Recipe.category` FK, `on_delete=PROTECT` |
| One-to-many | Recipe → RecipeStep | `RecipeStep.recipe` FK, `CASCADE` |
| One-to-many | User → Review, Recipe → Review | `Review.user`, `Review.recipe` FKs, `CASCADE` |
| Many-to-many | Recipe ↔ Ingredient | `Recipe.ingredients` through `RecipeIngredient` |
| Many-to-many | User ↔ Recipe (favorites) | `User.favorite_recipes` through `Favorite` |

## Constraints (data integrity)

| Constraint | Table | Rule |
|---|---|---|
| `one_review_per_user_per_recipe` | review | UNIQUE (user, recipe): one active rating per user per recipe |
| `review_rating_range` | review | CHECK 1 ≤ rating ≤ 5 |
| `unique_favorite_per_user` | favorite | UNIQUE (user, recipe) |
| `unique_ingredient_per_recipe` | recipeingredient | UNIQUE (recipe, ingredient) |
| `recipe_ingredient_quantity_positive` | recipeingredient | CHECK quantity IS NULL OR quantity > 0 |
| `unique_step_order_per_recipe` | recipestep | UNIQUE (recipe, order) |
| `recipe_step_order_positive` | recipestep | CHECK order ≥ 1 |
| `recipe_average_rating_range` | recipe | CHECK 0 ≤ average_rating ≤ 5 |
| `recipe_total_time_positive` | recipe | CHECK prep_time > 0 OR cook_time > 0 |
| `recipe_servings_positive` | recipe | CHECK servings ≥ 1 |
| `ingredient_name_not_empty` | ingredient | CHECK name ≠ '' |
| UNIQUE columns | various | `user.username`, `user.email`, `category.name`, `category.slug`, `recipe.slug`, `ingredient.name` |

Deletion rules: a category that still has recipes, and an ingredient that is
used by any recipe, cannot be deleted (`PROTECT`). Deleting a recipe removes
its ingredient links, steps, reviews and favorites (`CASCADE`).

## Design notes

* **Normalized ingredient names.** `Ingredient.save()` stores names trimmed and
  lower-cased, so "Tomato" and " tomato " are one row. This is what makes
  ingredient-based search work.
* **Cached rating statistics.** `Recipe.average_rating` and `rating_count` are
  recalculated from `Review` rows whenever a review is created, changed or
  deleted (`RecipeRepository.update_rating_stats`, called by
  `RatingRecalculationObserver`; deletions in the admin or by cascade are
  covered by a `post_delete` signal). Sorting by popularity is then a simple
  indexed query.
* **Staple ingredients.** `Ingredient.is_staple` marks salt, pepper and water,
  which the recommendation engine can treat as always available.
* **Optional ingredients.** `RecipeIngredient.is_optional` marks garnishes and
  extras that are never reported as "missing".
* **Indexes.** `recipe_popularity_idx` (average_rating, rating_count) for the
  popular list; `recipe_title_idx` for title search. Foreign keys and UNIQUE
  columns are indexed automatically.

## Data Access Layer (Repository pattern)

| Repository | Module | Main operations |
|---|---|---|
| `BaseRepository` | `apps/core/repositories.py` | `get_by_id`, `list_all`, `count`, `create`, `update`, `delete` |
| `RecipeRepository` | `apps/recipes/repositories.py` | `get_by_slug`, `get_detail`, `list_popular`, `list_related`, `search_by_title`, `filter_catalog`, `find_candidates_by_ingredients`, `update_rating_stats`, `exists_with_title`, `add_ingredient`, `add_steps`, `fill_missing_image_url` |
| `CategoryRepository` | `apps/recipes/repositories.py` | `get_by_slug`, `list_with_recipe_counts`, `list_with_covers` |
| `IngredientRepository` | `apps/ingredients/repositories.py` | `get_by_name`, `get_or_create`, `find_by_names`, `search_by_prefix`, `list_staples`, `mark_as_staples` |
| `ReviewRepository` | `apps/reviews/repositories.py` | `get_for`, `save_review` (create or update), `delete_for`, `list_for_recipe` |
| `FavoriteRepository` | `apps/users/repositories.py` | `add`, `remove`, `is_favorite`, `list_recipes_for_user`, `favorite_recipe_ids` |

## Sample data

`python manage.py seed_data` loads `data/sample_recipes.json`: 6 categories,
54 recipes (9 per category), 121 ingredients, 5 sample reviewers and their
ratings. The command is idempotent. Sample reviewers have unusable passwords.

Every sample recipe has an `image_url` pointing to a free photo on Unsplash
(Unsplash License), each checked by eye against its dish. `Recipe.image_src`
shows an uploaded image first, then `image_url`, then a category placeholder
from `static/img/placeholders/`. Re-running `seed_data` adds image URLs to
existing recipes that have none. It never overwrites a picture set by an admin.
