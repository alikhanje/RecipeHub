# RecipeHub — Requirements and Use Cases

## 1. Purpose and scope

RecipeHub is a website that makes finding and choosing recipes easier. Its
central idea is that users can start from the **ingredients they already
have** and see which dishes they can cook — and what is missing — instead of
starting from a recipe and buying everything for it.

**In scope:** recipe catalog with categories and filters, recipe search,
ingredient-based recommendations, recipe detail pages, user accounts,
ratings and reviews, favorites, approximate nutrition per serving, YouTube
video tutorials, user-submitted recipes, recipe import from files, staff back
office (Django admin).

**Out of scope:** social features (following, comments on reviews), editing a
shared recipe after publishing, moderation queue, meal planning, shopping
lists, translated recipe content (only the interface is available in English
and Russian).

### Actors

| Actor | Description |
|---|---|
| **Visitor** | Anyone using the site without logging in |
| **Registered user** | A visitor with an account who is logged in |
| **Administrator** | Staff user who manages data in the Django admin and runs management commands |

---

## 2. Functional requirements

Priority: **M** = must have, **S** = should have.
"Verified by" names the test module(s) in `tests/`.

### 2.1 Homepage

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-01 | The homepage shows popular recipes ranked by average user rating (recipes without ratings are not shown) | M | `core.views.home`, `RecipeQueryService.get_popular_recipes` | `integration/test_home_page.py` |
| FR-02 | Recipe cards show image, name, rating and cooking time | M | `templates/partials/recipe_card.html` | `test_home_page.py`, `test_recipe_pages.py` |
| FR-03 | The homepage has a section with the food categories | M | `CategoryRepository.list_with_covers` | `test_home_page.py` |
| FR-04 | A search bar for finding recipes is available | M | Header search form on every page, search page | `test_recipe_pages.py` |
| FR-05 | The homepage has a prominent ingredient-based search section | M | Hero form + "Find recipes by ingredients" section | `test_home_page.py` |

### 2.2 Ingredient-based recipe search

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-06 | Users can enter multiple ingredients at once | M | `IngredientSearchForm`, `parse_ingredient_input`, chips input | `test_recommendations.py`, `test_ingredient_search_page.py` |
| FR-07 | The system analyses the entered ingredients (normalization, de-duplication, singular/plural matching, unknown ingredients reported) | M | `RecommendationService._resolve` | `test_recommendations.py` |
| FR-08 | The system finds recipes that can be prepared with the ingredients | M | `RecommendationService.recommend`, `ExactMatchStrategy` | `test_recommendations.py` |
| FR-09 | Results are sorted by ingredient match percentage | M | `BestMatchStrategy` | `unit/test_strategies.py`, `test_recommendations.py` |
| FR-10 | For each recipe the missing ingredients are shown | M | `RecipeMatch.missing`, results template | `test_ingredient_search_page.py` |
| FR-11 | At least three matching algorithms: Exact, Partial, Best match; the user can choose | M | `apps/recommendations/strategies.py` | `test_strategies.py`, `test_ingredient_search_page.py` |
| FR-12 | Pantry staples (salt, pepper, water) and optional ingredients are not reported as missing | S | `RecommendationService.analyze`, `Ingredient.is_staple`, `RecipeIngredient.is_optional` | `test_recommendations.py` |
| FR-13 | Ingredient names are suggested while typing (autocomplete) | S | `/ingredients/suggest/`, `static/js/ingredient-input.js` | `test_ingredient_search_page.py` |

### 2.3 Recipe catalog and search

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-14 | A catalog with the categories Main Courses, Soups, Salads, Appetizers, Desserts, Breakfast | M | `Category` model, sample data, catalog page | `test_seed_data.py`, `test_recipe_pages.py` |
| FR-15 | Filter by category | M | `CatalogFilterForm`, `RecipeRepository.filter_catalog` | `test_recipe_pages.py`, `test_repositories.py` |
| FR-16 | Filter by cooking time | M | as above (`max_time`) | as above |
| FR-17 | Filter by user rating | M | as above (`min_rating`) | as above |
| FR-18 | Sort the catalog (popular, quickest, newest, name) and paginate it, keeping filters | S | `SORT_OPTIONS`, `Paginator`, `query_replace` tag | `test_recipe_pages.py` |
| FR-19 | Search recipes by name | M | `RecipeRepository.search_by_title` | `test_recipe_pages.py`, `test_repositories.py` |

### 2.4 Recipe details

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-20 | Each recipe has its own page with image, name, description, ingredients with quantities, step-by-step instructions, preparation and cooking time, category, average rating and user reviews | M | `recipes.views.recipe_detail`, `detail.html` | `test_recipe_pages.py` |
| FR-21 | Authenticated users can rate recipes (1–5 stars) and leave a review | M | `ReviewForm`, `reviews.views.submit_review`, `ReviewService` | `test_review_views.py` |
| FR-22 | Related recipes from the same category are suggested | S | `RecipeRepository.list_related` | `test_recipe_pages.py` |

### 2.5 User system

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-23 | User registration (username, e-mail, password) | M | `SignUpForm`, `users.views.signup` | `test_authentication.py` |
| FR-24 | Login and logout | M | `RecipeHubLoginView`, `RecipeHubLogoutView` | `test_authentication.py` |
| FR-25 | Rating functionality with **one active rating per user per recipe** (submitting again updates it; users can delete their own review) | M | DB constraint `one_review_per_user_per_recipe`, `ReviewRepository.save_review` | `test_database_relationships.py`, `test_review_views.py` |
| FR-26 | Add and remove recipes from favorites; list of favorites | M | `FavoriteService`, `toggle_favorite`, favorites page | `test_favorites.py` |
| FR-27 | Actions for authenticated users only are restricted (rating, reviewing, favorites, favorites page) | M | Login checks in views and services | `test_review_views.py`, `test_favorites.py`, `test_security.py` |
| FR-28 | The average rating is recalculated automatically whenever a rating is added, changed or deleted (including deletions in the admin) | M | Observer pattern, `apps/reviews/signals.py` | `test_rating_observers.py`, `test_review_deletion_paths.py` |

### 2.6 Data management

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-29 | Initial sample data (54 recipes, 9 in each category, with photos) loaded by a repeatable script without duplicates | M | `manage.py seed_data` | `test_seed_data.py`, `test_recipe_images.py` |
| FR-30 | Import recipes from external JSON and CSV files | M | Adapter pattern, `manage.py import_recipes` | `unit/test_adapters.py`, `test_recipe_import.py` |
| FR-31 | Recipes are created according to the rules of their category | M | Factory Method pattern | `test_factory_method.py` |
| FR-32 | Administrators manage recipes, ingredients, reviews and users in a back office | S | Django admin registrations | `test_review_deletion_paths.py`, `test_security.py` |

### 2.7 Nutrition, video tutorials and user recipes

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-33 | Every recipe shows approximate nutrition per serving: calories, protein, fat, carbs — on the detail page and on recipe cards | M | `Recipe.calories`, `protein_grams`, `fat_grams`, `carbs_grams`; `detail.html`, `recipe_card.html` | `test_nutrition_and_video.py` |
| FR-34 | Every recipe shows a matching YouTube video tutorial embedded on its page, with a link to YouTube | M | `Recipe.video_url`, `apps/recipes/video.py`, `detail.html` | `test_nutrition_and_video.py`, `unit/test_video.py` |
| FR-35 | Logged-in users can share their own recipes (title, category, description, times, servings, difficulty, ingredients with quantities, steps, optional photo, YouTube link and nutrition) | M | `RecipeSubmissionForm`, `RecipeSubmissionService`, `recipes.views.submit_recipe` | `test_recipe_submission.py` |
| FR-36 | Shared recipes follow the same category rules as imported ones (Factory Method) and appear in catalog, search and ingredient search | M | `RecipeFactoryProvider` used by `RecipeSubmissionService` | `test_recipe_submission.py` |
| FR-37 | Users see a list of the recipes they shared; only the author (or staff) can delete a recipe | M | `recipes.views.my_recipes`, `delete_recipe`, `RecipeSubmissionService.can_delete` | `test_recipe_submission.py` |
| FR-38 | Nutrition values and video links are validated (plausible ranges; YouTube links only) for imports and submissions | S | `RecipeFactory.validate`, form validation | `test_nutrition_and_video.py`, `test_recipe_submission.py` |

### 2.8 Languages

| ID | Requirement | Pri. | Implementation | Verified by |
|---|---|---|---|---|
| FR-39 | The interface is available in English and Russian: navigation, buttons, forms, validation and flash messages, units, times, difficulty and category names | S | Django i18n (`gettext`, `{% translate %}`), `locale/ru/LC_MESSAGES/django.po` | `test_i18n.py`, `unit/test_translations.py` |
| FR-40 | Users switch the language with an EN / RU control in the header and stay on the same page; the choice is remembered; Russian pages have their own addresses under `/ru/` | S | `set_language` view, `LocaleMiddleware`, `i18n_patterns`, `default_language_path` tag | `test_i18n.py` |
| FR-41 | Russian units (г, кг, мл, ч. л., ст. л., шт., …), a decimal comma and «по желанию» / «по вкусу» are understood when sharing a recipe | C | `UNIT_ALIASES` and `parse_ingredient_line` in `apps/recipes/adapters.py` | `unit/test_adapters.py`, `test_i18n.py` |

---

## 3. Non-functional requirements

| ID | Category | Requirement | How it is met |
|---|---|---|---|
| NFR-01 | Security | Protection against SQL injection, XSS, CSRF, clickjacking, open redirects, unsafe uploads | ORM only, auto-escaping, CSP, CSRF middleware, `X-Frame-Options`, redirect validation (see [architecture.md §7](architecture.md#7-security-architecture-summary)) |
| NFR-02 | Security | Passwords stored hashed and validated for strength | Django PBKDF2 hashing, password validators |
| NFR-03 | Security | Brute-force protection on login | Lockout after 5 failures / 15 min per IP + username |
| NFR-04 | Security | Static analysis with Bandit shows no unresolved issues | Bandit: 0 issues, no `# nosec` ([report](reports/bandit.txt)) |
| NFR-05 | Security | Secrets are not stored in source code | `.env` / environment variables; app refuses to start in production without a secret key |
| NFR-06 | Performance | Pages use a bounded number of database queries, independent of data size | `select_related` / `prefetch_related`; detail page ≤ 6 queries, recommendations ≤ 3 (tested) |
| NFR-07 | Performance | Popular recipes are cached and the cache is refreshed when ratings change | `cache.get_or_set` + `PopularRecipesCacheObserver` (tested: 0 queries on cache hit) |
| NFR-08 | Usability | Responsive layout for desktop and mobile | CSS grid/flex layouts with breakpoints at 1100, 900, 768, 560 px |
| NFR-09 | Usability / accessibility | Keyboard and screen-reader friendly | Semantic HTML, labels, `aria-*` attributes, skip link, visible focus styles, keyboard-operable chips and star input |
| NFR-10 | Usability | Light, modern design: white/cream backgrounds, green accent, food photography, rounded cards | `static/css/main.css`, Unsplash photos |
| NFR-11 | Reliability | Data integrity enforced by the database | PK, FK, UNIQUE and CHECK constraints; transactions around multi-step writes |
| NFR-12 | Reliability | The site degrades gracefully: works without JavaScript; shows placeholders when photos cannot load | Progressive enhancement; `data-fallback` images |
| NFR-13 | Maintainability | Layered architecture with separate models, views, services, repositories, factories, strategies, adapters, templates | See [architecture.md](architecture.md) |
| NFR-14 | Maintainability | All code, names and comments in English; documented modules | Module and class docstrings throughout |
| NFR-15 | Testability | Automated unit and integration tests with pytest; high coverage | 473 tests, 99 % coverage ([report](reports/test-coverage.txt)) |
| NFR-16 | Portability | Migration from SQLite to PostgreSQL without code changes | Database selected via `DB_ENGINE`; ORM only |
| NFR-17 | Compatibility | Python 3.12+; current desktop and mobile browsers | `requires-python = ">=3.12"`; standard HTML/CSS/JS |

---

## 4. Use cases

### UC-01 Find recipes by available ingredients

| | |
|---|---|
| **Actor** | Visitor (or registered user) |
| **Goal** | Find dishes that can be cooked with the ingredients at hand |
| **Preconditions** | Recipes exist in the database |
| **Trigger** | The user opens the home page or "What can I cook?" |

**Main flow**

1. The user types ingredients into the ingredient field; suggestions appear while typing and each confirmed ingredient becomes a chip.
2. The user chooses a matching mode (default: Best match) and clicks **Find recipes**.
3. The system normalizes the input, recognizes the ingredients (including singular/plural forms) and finds candidate recipes.
4. The system calculates, for every candidate, the matched and missing required ingredients and the match percentage.
5. The selected strategy filters and ranks the results.
6. The system shows the recipes with match bar, percentage, "You have" and "Missing" lists.
7. The user opens a recipe from the list (→ recipe detail page).

**Alternative flows**

* 3a. Some ingredients are unknown → the system lists them in a warning and continues with the known ones.
* 3b. No ingredient is known → the system says so and shows no results.
* 5a. The chosen strategy finds nothing (e.g. Exact match) → the system offers to try Best match.
* 1a. JavaScript is disabled → the user types a comma-separated list into a plain text box; the flow continues at step 2.

**Postconditions:** none (read-only).
**Related requirements:** FR-05 – FR-13.

### UC-02 Rate and review a recipe

| | |
|---|---|
| **Actor** | Registered user |
| **Goal** | Share an opinion about a recipe |
| **Preconditions** | The user is logged in; the recipe exists |

**Main flow**

1. The user opens a recipe detail page and scrolls to **Reviews**.
2. The user selects 1–5 stars and optionally writes a comment.
3. The user clicks **Submit review**.
4. The system validates the input and saves the review.
5. The system publishes a *RatingSubmitted* event; observers recalculate the recipe's average rating and rating count, refresh the cached popular-recipes list and write an audit log entry.
6. The system shows the recipe again with a confirmation message, the updated average and the user's review marked "you".

**Alternative flows**

* 1a. The user is not logged in → the page shows "Log in or create an account to rate this recipe"; after logging in the user returns to the recipe.
* 3a. The user already reviewed the recipe → the form is pre-filled; submitting updates the existing review (still one review per user).
* 4a. No star selected or comment longer than 2000 characters → nothing is saved; an error message is shown.
* 6a. The user clicks **Delete my review** → the review is deleted and the average recalculated.

**Postconditions:** exactly one review by the user exists for the recipe; the recipe's average rating and rating count are up to date.
**Related requirements:** FR-21, FR-25, FR-27, FR-28.

### UC-03 Browse the catalog with filters

| | |
|---|---|
| **Actor** | Visitor |
| **Goal** | Find a recipe by category, time available and quality |
| **Preconditions** | Recipes exist |

**Main flow**

1. The user opens **Recipes** (or clicks a category tile on the home page).
2. The system shows all recipes sorted by popularity, 12 per page, with category buttons and recipe counts.
3. The user selects a category, a maximum cooking time and a minimum rating, and applies the filters.
4. The system shows only matching recipes and the number found.
5. The user changes the sort order or moves to the next page; the filters are kept.
6. The user opens a recipe.

**Alternative flows**

* 4a. No recipe matches → the system shows an empty state with a link to show all recipes.
* 3a. The URL contains invalid filter values → they are ignored and the remaining valid filters are applied.

**Postconditions:** none (read-only).
**Related requirements:** FR-14 – FR-18.

### UC-04 Register and log in

| | |
|---|---|
| **Actor** | Visitor |
| **Goal** | Get an account to rate recipes and save favorites |

**Main flow**

1. The visitor clicks **Sign up** and enters username, e-mail and password (twice).
2. The system validates the data (unique username and e-mail, password rules).
3. The system creates the account, logs the user in and shows a welcome message; if the visitor came from a recipe, they return to it.
4. Later the user logs out (button) and logs in again with username and password.

**Alternative flows**

* 2a. Invalid data (e-mail already used, weak or mismatching password) → errors are shown next to the fields; no account is created.
* 4a. Wrong password → an error is shown; after 5 failures from the same address the account is locked there for 15 minutes.

**Postconditions:** the user account exists; the user is logged in.
**Related requirements:** FR-23, FR-24, NFR-02, NFR-03.

### UC-05 Save a recipe to favorites

| | |
|---|---|
| **Actor** | Registered user |
| **Goal** | Keep recipes to cook later |

**Main flow**

1. On a recipe page the user clicks **Save to favorites**.
2. The system saves the favorite; the button changes to "Saved to favorites" without reloading the page.
3. The user opens **Favorites** in the header and sees all saved recipes, newest first.
4. The user clicks **Remove from favorites** on a recipe; it disappears from the list.

**Alternative flows**

* 1a. The user is not logged in → the system redirects to the login page and back to the recipe afterwards.
* 2a. JavaScript is disabled → the form is submitted normally and the page reloads with a confirmation message.

**Postconditions:** the favorite exists (or no longer exists) exactly once.
**Related requirements:** FR-26, FR-27.

### UC-06 Import recipes from a file (administrator)

| | |
|---|---|
| **Actor** | Administrator |
| **Goal** | Add many recipes from an external JSON or CSV file |
| **Preconditions** | The six categories exist (created by `seed_data`) |

**Main flow**

1. The administrator runs `python manage.py import_recipes recipes.csv`.
2. The system selects the adapter by file extension and converts each record into the internal `RecipeData` format (category aliases, unit aliases, quantities such as "1 1/2", free-text ingredient lines).
3. For each recipe the system chooses the factory of its category, which validates the category rules and creates the recipe with its ingredients and steps.
4. The system prints which recipes were created, skipped (already existing) and rejected, with reasons.

**Alternative flows**

* 2a. Unsupported file type, unreadable file or file larger than the configured limit → the command stops with an error message.
* 2b. A single record is malformed → it is reported with its line number; the other records are imported.
* 3a. A recipe breaks a category rule (e.g. a soup without cooking time) → it is reported and not created.

**Postconditions:** valid new recipes exist; nothing is duplicated.
**Related requirements:** FR-29 – FR-31.
