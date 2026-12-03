# RecipeHub — Team Roles

The project was developed by a team of two. The work is split **vertically,
by feature**: each member owns complete features, from the database tables
through the business logic and design patterns to the web pages and their
tests. Both parts were developed in parallel, and each member can present
their features independently at the defence.

| | Student 1 — Recipes | Student 2 — Users, Ratings and Recommendations |
|---|---|---|
| Name | _Alikhan_ | _Temirlan_ |
| Features | Recipe catalog, search, recipe details, nutrition (calories, protein, fat, carbs), YouTube video tutorials, recipe import, sample data, home page | Ingredient-based search, ratings and reviews, accounts, favorites, sharing own recipes, Russian version of the interface |
| Database tables | `Category`, `Recipe`, `RecipeIngredient`, `RecipeStep` | `User`, `Review`, `Favorite`, `Ingredient` |
| Design patterns | **Factory Method**, **Adapter**, **Singleton** | **Strategy**, **Observer** |
| Cross-cutting | Project setup and configuration, visual design (CSS) | Security (CSRF, CSP, login lockout, Bandit) |

## Student 1 — Recipes

**Features (database → logic → pages)**

* **Recipe data:** models `Category`, `Recipe`, `RecipeIngredient`, `RecipeStep`
  with their constraints; `RecipeRepository`, `CategoryRepository` and the
  generic `BaseRepository`
* **Factory Method:** category-specific factories (`SoupFactory`, `DessertFactory`, ...)
* **Adapter:** JSON / CSV recipe import, `import_recipes` command
* **Singleton:** thread-safe `ConfigurationService` used by the whole application
* **Nutrition and video tutorials:** nutrition fields per serving, YouTube link
  validation and embedding (`apps/recipes/video.py`), CSP `frame-src`
* **Sample data:** 54 recipes with photos, nutrition values and video
  tutorials, `seed_data` command
* **Pages:** recipe catalog (filters, sorting, pagination), search by name,
  recipe detail page, home page (popular recipes, categories)
* **Cross-cutting:** project setup (Django settings, environment variables,
  PostgreSQL support), base layout, CSS design and responsive layout

**Code**

| Area | Files |
|---|---|
| Models and repositories | `apps/recipes/models.py`, `apps/recipes/repositories.py`, `apps/core/repositories.py` |
| Factory Method / Adapter | `apps/recipes/factories.py`, `apps/recipes/adapters.py`, `apps/recipes/dto.py` |
| Nutrition and video | `apps/recipes/video.py`, nutrition/video fields in `apps/recipes/models.py`, nutrition and video sections of `detail.html` and `recipe_card.html` |
| Singleton | `apps/core/patterns/singleton.py`, `apps/core/config.py` |
| Services, views, forms | `RecipeImportService`, `RecipeQueryService` in `apps/recipes/services.py`; catalog, search and detail views; catalog and search forms; `apps/core/views.py` |
| Commands and data | `apps/recipes/management/commands/`, `data/` |
| Templates and design | `templates/` (base, header, footer, cards), `apps/recipes/templates/`, `apps/core/templates/`, `apps/core/templatetags/`, `static/css/main.css`, `static/img/` |
| Configuration | `config/settings.py`, `config/urls.py` |

**Tests:** `test_singleton.py`, `test_adapters.py`, `test_model_helpers.py`,
`test_template_tags.py`, `test_factory_method.py`, `test_recipe_import.py`,
`test_seed_data.py`, `test_recipe_images.py`, `test_recipe_pages.py`,
`test_home_page.py`, `test_project_setup.py`, `test_edge_cases.py`,
`test_video.py`, `test_nutrition_and_video.py`

**Documentation:** `docs/architecture.md`; Factory Method, Adapter and
Singleton sections of `docs/design-patterns.md`; recipe tables in `docs/database.md`

## Student 2 — Users, Ratings and Recommendations

**Features (database → logic → pages)**

* **User data:** models `User`, `Review`, `Favorite`, `Ingredient` with their
  constraints (one review per user per recipe, unique favorites, normalized
  ingredient names); `ReviewRepository`, `FavoriteRepository`, `IngredientRepository`
* **Strategy:** Exact / Partial / Best match algorithms and `RecommendationService`
* **Observer:** rating events, average-rating recalculation, cache refresh,
  audit log, delete signal bridge
* **Sharing recipes:** `RecipeSubmissionForm` (free-text ingredients, photo
  upload, YouTube link, nutrition), `RecipeSubmissionService` (uses the
  category factories, author, deletion rights), "My recipes" page
* **Pages:** "What can I cook?" with ingredient chips and autocomplete,
  sign-up / login / logout, rating and review form, favorites page,
  "Share a recipe" and "My recipes"
* **Cross-cutting:** security — CSRF and POST-only actions, open-redirect
  protection, login lockout, Content Security Policy, Bandit analysis
* **Russian version:** Django i18n setup, EN / RU switch, Russian
  translation of all interface text, `.po` → `.mo` compiler, Russian units
  in the ingredient-line parser

**Code**

| Area | Files |
|---|---|
| Models and repositories | `apps/users/models.py`, `apps/reviews/models.py`, `apps/ingredients/models.py`, `apps/users/repositories.py`, `apps/reviews/repositories.py`, `apps/ingredients/repositories.py` |
| Strategy | `apps/recommendations/strategies.py`, `apps/recommendations/services.py`, `apps/recommendations/forms.py`, `apps/recommendations/views.py` |
| Observer | `apps/core/patterns/observer.py`, `apps/reviews/events.py`, `apps/reviews/observers.py`, `apps/reviews/signals.py`, `apps/reviews/services.py` |
| Accounts, reviews, favorites | `apps/users/views.py`, `apps/users/forms.py`, `apps/users/services.py`, `apps/users/throttling.py`, `apps/reviews/views.py`, `apps/reviews/forms.py`, `apps/ingredients/views.py` |
| Sharing recipes | `RecipeSubmissionForm` in `apps/recipes/forms.py`, `RecipeSubmissionService` in `apps/recipes/services.py`, `submit_recipe` / `my_recipes` / `delete_recipe` views, `recipes/submit.html`, `recipes/my_recipes.html` |
| Templates and scripts | `apps/recommendations/templates/`, `apps/users/templates/`, `static/js/ingredient-input.js`, `static/js/main.js` |
| Russian version | `locale/ru/LC_MESSAGES/django.po`, `apps/core/translations.py`, `apps/core/i18n_extract.py`, `apps/core/management/commands/compiletranslations.py`, language settings in `config/settings.py` and `config/urls.py`, switcher in `templates/partials/header.html` |

**Tests:** `test_observer.py`, `test_strategies.py`, `test_recommendations.py`,
`test_ingredient_search_page.py`, `test_rating_observers.py`,
`test_review_deletion_paths.py`, `test_review_views.py`,
`test_authentication.py`, `test_login_throttling.py`, `test_favorites.py`,
`test_security.py`, `test_recipe_submission.py`, `test_i18n.py`,
`test_translations.py`

**Documentation:** `docs/requirements.md` (requirements and use cases),
`docs/testing.md`, `docs/risks-and-limitations.md`; Strategy and Observer
sections of `docs/design-patterns.md`; user, review and ingredient tables in
`docs/database.md`

## Shared work

* `test_database_relationships.py` and `test_repositories.py` — each member
  wrote the tests for their own tables and repositories
* `README.md`, ER diagram, code reviews of each other's features
* Final testing, Bandit report and preparation of the defence

## How the features work together

* A recipe page (Student 1) shows the review form and favorite button (Student 2).
* When a user rates a recipe (Student 2), the Observer updates the recipe's
  average rating (Student 1's model), and the popular list on the home page
  (Student 1) refreshes automatically.
* The ingredient search (Student 2) finds recipes through `RecipeRepository`
  (Student 1); its default strategy comes from the configuration Singleton (Student 1).
* The seed command (Student 1) creates sample ratings through `ReviewService`
  (Student 2), so both parts are exercised together.
* A recipe shared by a user (Student 2) is created by the category factories
  (Student 1) and shows nutrition and its video tutorial (Student 1) like any
  other recipe.
