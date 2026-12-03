# RecipeHub — Testing and Security Analysis

## 1. Summary

| Metric | Result |
|---|---|
| Automated tests | **473** (151 unit, 322 integration), all passing |
| Statement coverage of application code | **99 %** (2,002 statements, 13 not executed) — [full report](reports/test-coverage.txt) |
| Bandit static security analysis | **0 issues** (Low/Medium/High), 3,681 lines scanned, no `# nosec` — [full report](reports/bandit.txt) |
| `manage.py check --deploy` (debug off) | 1 informational warning (HSTS preload, an opt-in browser list) |
| Migrations in sync with models | Yes (`makemigrations --check`) |
| Russian catalog complete and compiled | Yes — every interface string translated, `.mo` matches `.po` (checked by tests) |

## 2. Tools

| Tool | Role |
|---|---|
| **pytest** | Test runner; plain `assert` statements, fixtures, parametrized tests |
| **pytest-django** | Creates a fresh test database, provides the Django test client and fixtures such as `client`, `settings`, `django_assert_num_queries` |
| **pytest-cov** | Measures which lines of code the tests execute |
| **Bandit** | Static analysis that finds common security problems in Python code |

## 3. How to run

```bash
python -m pytest                     # all tests
python -m pytest -m unit             # only unit tests
python -m pytest -m integration      # only integration tests
python -m pytest tests/unit/test_strategies.py -v    # one file, verbose
python -m pytest --cov               # with coverage report
bandit -c pyproject.toml -r apps config               # security analysis
```

Configuration lives in `pyproject.toml` (`[tool.pytest.ini_options]`,
`[tool.coverage.*]`, `[tool.bandit]`).

## 4. Test strategy

| Level | What is tested | Characteristics | Location |
|---|---|---|---|
| **Unit** | A single class or function in isolation: Singleton, EventManager, matching strategies, adapter parsing, template helpers, model helpers | No HTTP; most need no database; run in under a second | `tests/unit/` |
| **Integration** | Several layers together: HTTP request → view → form → service → repository → database, plus management commands and the admin | Real test database; Django test client | `tests/integration/` |

Principles:

* **Every design pattern has dedicated tests** in both its isolated form and
  its use inside the application (e.g. `test_strategies.py` and
  `test_recommendations.py`).
* **Behaviour, not implementation:** tests check what the user or caller
  observes (status codes, page content, database state, query counts).
* **Database constraints are tested against the database**, not just the
  Python validation (`test_database_relationships.py`).
* **Security is tested explicitly**: CSRF rejection, POST-only endpoints,
  login requirements, open redirects, escaping, CSP header, lockout.
* **Isolation:** each test runs in a rolled-back transaction; an autouse
  fixture clears the cache and reloads the configuration singleton before
  each test (`tests/conftest.py`).
* Shared factory fixtures (`make_user`, `make_recipe`, `all_categories`,
  `recipehub_settings`) keep tests short and readable.

## 5. Test modules

| Module | Tests* | Covers |
|---|---|---|
| `unit/test_singleton.py` | 7 | Singleton: one instance, thread safety under concurrent first access, validation, reload |
| `unit/test_observer.py` | 6 | Observer: subscribe/notify order, event-type filtering, unsubscribe, error propagation |
| `unit/test_strategies.py` | 9 | Strategy: exact/partial/best selection and ordering, registry, configuration default |
| `unit/test_adapters.py` | 19 | Adapter: unit/category aliases, quantity and ingredient-line parsing, JSON and CSV translation, error reporting |
| `unit/test_model_helpers.py` | 6 | Name normalization, quantity display, slugs, total time |
| `unit/test_template_tags.py` | 5 | Star rating, time formatting, pagination query strings, fill steps |
| `unit/test_translations.py` | 15 | `.po` parser and `.mo` writer (read back with Python's `gettext`), `compiletranslations` command, string extractor, every interface string translated with the same placeholders, committed `.mo` up to date |
| `unit/test_video.py` | 4 | YouTube link parsing (watch, youtu.be, embed, shorts), rejection of other sites, canonical and embed URLs |
| `integration/test_factory_method.py` | 10 | Factory Method: provider, per-category defaults and rules, validation, transactions |
| `integration/test_recipe_import.py` | 5 | Adapter + Factory together; `import_recipes` command |
| `integration/test_rating_observers.py` | 11 | Observer in the app: recalculation, cache invalidation, audit log, rollback, validation |
| `integration/test_review_deletion_paths.py` | 6 | Ratings stay correct after site, admin, cascade and bulk deletes |
| `integration/test_recommendations.py` | 15 | Recommendation algorithm on real data: all strategies, staples, optional ingredients, plurals, limits, query count, extensibility |
| `integration/test_ingredient_search_page.py` | 11 | "What can I cook?" page and autocomplete endpoint |
| `integration/test_recipe_pages.py` | 16 | Catalog filters, sorting, pagination, search, detail page, 404 |
| `integration/test_home_page.py` | 15 | Home sections, popular ranking, category covers, caching, quick starts, error pages, footer |
| `integration/test_authentication.py` | 12 | Registration, login, logout, redirects, CSRF |
| `integration/test_login_throttling.py` | 7 | Brute-force lockout |
| `integration/test_review_views.py` | 12 | Rating/review views and detail page states |
| `integration/test_favorites.py` | 11 | Favorites service and views (form and JSON) |
| `integration/test_database_relationships.py` | 16 | One-to-many, many-to-many, PROTECT/CASCADE, UNIQUE and CHECK constraints |
| `integration/test_repositories.py` | 17 | Every repository method |
| `integration/test_security.py` | 9 | CSP, security headers, cookies, access rules, production settings |
| `integration/test_seed_data.py` | 7 | Seed script: 50-60 recipes evenly spread, every recipe complete, idempotency, photos, staples, quiet output |
| `integration/test_recipe_images.py` | 6 | Image URLs through adapters/factories, placeholders, backfill |
| `integration/test_edge_cases.py` | 12 | Edge cases found through the coverage report |
| `integration/test_project_setup.py` | 5 | Apps installed, custom user model, basic page rendering |
| `integration/test_nutrition_and_video.py` | 13 | Nutrition and video through import, factory rules, detail page and cards, CSP `frame-src`, sample data consistency, seed backfill, reserved slugs |
| `integration/test_i18n.py` | 18 | English / Russian: `/ru/` addresses, switching both ways from any page, cookie, external `next` ignored, translated pages, units, times, counts, flash messages, form errors, Russian units in shared recipes |
| `integration/test_recipe_submission.py` | 25 | Sharing recipes: login, valid submission, photo upload, validation and size limits, Factory category rules, ingredient search, my recipes, deletion rights |

\* Number of test functions; parametrized functions run several times, giving 473 test runs in total.

## 6. Test cases

Format: **ID — what is checked — input/steps — expected result — automated test** (`file::function`).

### 6.1 Design patterns

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-01 | Singleton returns one instance | Call `ConfigurationService()` twice | Same object | `unit/test_singleton.py::test_configuration_service_returns_same_instance` |
| TC-02 | Singleton is thread-safe | 16 threads create the instance simultaneously (slow constructor) | Constructor runs exactly once; all threads get the same object | `unit/test_singleton.py::test_singleton_is_thread_safe_under_concurrent_first_access` |
| TC-03 | Invalid configuration is rejected | Unknown key, wrong type, out-of-range values | `ImproperlyConfigured` raised | `unit/test_singleton.py::test_invalid_configuration_is_rejected` |
| TC-04 | Factory provider picks the category factory | Each of the 6 category slugs | Matching concrete factory class | `integration/test_factory_method.py::test_provider_returns_the_right_factory` |
| TC-05 | Factory applies category defaults | Recipe data without servings/difficulty for each category | e.g. soups 6 servings, desserts 8 servings | `integration/test_factory_method.py::test_each_factory_applies_its_category_defaults` |
| TC-06 | Category rule enforced | Soup / main course with cooking time 0 | `RecipeValidationError`; nothing saved | `integration/test_factory_method.py::test_cooked_categories_require_cooking_time` |
| TC-07 | JSON adapter translates external format | JSON with "grams", "Dessert", "1/2", unknown unit | Internal `RecipeData` with `g`, `desserts`, `0.50`, unit kept in note | `unit/test_adapters.py::test_json_adapter_translates_to_internal_format` |
| TC-08 | CSV adapter parses free-text ingredients | CSV row "200 g red lentils; 1 onion, chopped; salt" | Three `IngredientLine`s with correct quantity, unit, note | `unit/test_adapters.py::test_csv_adapter_translates_rows` |
| TC-09 | Both adapters satisfy one interface | Same recipe as JSON and as CSV | Identical `RecipeData` | `unit/test_adapters.py::test_json_and_csv_produce_the_same_internal_recipe` |
| TC-10 | Import reports bad rows without stopping | File with valid, rule-breaking, unknown-category and broken records | Valid recipe created; 3 errors reported | `integration/test_recipe_import.py::test_import_collects_adapter_and_factory_errors` |
| TC-11 | Observers notified in order | Two observers subscribed, one event | Both called, in subscription order | `unit/test_observer.py::test_notify_calls_subscribers_in_order` |
| TC-12 | Rating triggers recalculation | Two users rate 5 and 4 | Recipe average 4.50, count 2 | `integration/test_rating_observers.py::test_submitting_rating_recalculates_recipe_rating` |
| TC-13 | New rating reflected in cached popular list | Popular list cached; low-ranked recipe receives 5 stars | Next request shows it first | `integration/test_rating_observers.py::test_new_rating_is_reflected_in_cached_popular_list` |
| TC-14 | Failing observer rolls back | Observer raises an error | Review not saved | `integration/test_rating_observers.py::test_failing_observer_rolls_back_the_review` |
| TC-15 | Admin/cascade delete recalculates | Delete review in admin; delete a user | Averages updated | `integration/test_review_deletion_paths.py::test_admin_delete_recalculates`, `::test_deleting_a_user_cascades_and_recalculates` |
| TC-16 | Exact strategy | Matches with and without missing ingredients | Only complete recipes | `unit/test_strategies.py::test_exact_match_returns_only_complete_recipes` |
| TC-17 | Partial strategy | Same matches, minimum 0 % | Incomplete recipes, fewest missing first | `unit/test_strategies.py::test_partial_match_excludes_complete_and_ranks_by_fewest_missing` |
| TC-18 | Best strategy | Same matches | All relevant recipes by match % descending | `unit/test_strategies.py::test_best_match_ranks_everything_by_percentage` |
| TC-19 | Strategy switch at runtime | `set_strategy()` from Exact to Best | Results change; service code unchanged | `integration/test_recommendations.py::test_switching_strategy_at_runtime_changes_results` |
| TC-20 | New strategy plugs in | Register a custom strategy with `@register_strategy` | Service uses it without modification | `integration/test_recommendations.py::test_new_strategy_can_be_plugged_in_without_changing_the_service` |

### 6.2 Ingredient-based recommendations

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-21 | Best match with missing list | "egg, milk, butter, flour" | Omelette 100 %, Pancakes 80 % missing "sugar", Cake 50 % | `integration/test_recommendations.py::test_best_match_ranks_by_percentage_and_shows_missing` |
| TC-22 | Staples and optional ingredients | Recipe with salt (staple) and basil (optional) | Neither appears as missing | `integration/test_recommendations.py::test_optional_ingredients_are_matched_but_never_missing` |
| TC-23 | Unknown ingredients and plurals | "Tomatoes, eggs, dragon fruit" | Recognized: egg, tomato; unknown: dragon fruit | `integration/test_recommendations.py::test_unknown_ingredients_are_reported_and_plurals_resolved` |
| TC-24 | Input parsing | "Tomato, onion;\n TOMATO ,, garlic" | ["tomato", "onion", "garlic"] | `integration/test_recommendations.py::test_parse_ingredient_input_splits_normalizes_and_dedupes` |
| TC-25 | Bounded query count | Search with four ingredients | ≤ 3 SQL queries | `integration/test_recommendations.py::test_recommendation_uses_a_fixed_number_of_queries` |
| TC-26 | Results page | GET with ingredients and strategy | "100% match", "You have everything you need!", "Missing: sugar" | `integration/test_ingredient_search_page.py::test_best_match_results_show_percentage_and_missing` |

### 6.3 Users, authentication, ratings and favorites

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-27 | Registration | Valid username, e-mail, password | User created (password hashed), logged in, welcome message | `integration/test_authentication.py::test_signup_creates_user_and_logs_in` |
| TC-28 | Duplicate e-mail | E-mail of an existing user in other letter case | Error; no user created | `integration/test_authentication.py::test_signup_rejects_duplicate_email_case_insensitively` |
| TC-29 | Weak / mismatching password | "12345678", differing passwords | Validation errors; not logged in | `integration/test_authentication.py::test_signup_validation_errors` |
| TC-30 | Login / wrong password | Correct and wrong credentials | Logged in / error message | `integration/test_authentication.py::test_login_with_valid_credentials`, `::test_login_with_wrong_password_fails` |
| TC-31 | Logout only via POST | GET then POST to logout | GET 405 (still logged in), POST logs out | `integration/test_authentication.py::test_logout_requires_post` |
| TC-32 | Brute-force lockout | 3 wrong passwords (limit 3), then correct password | HTTP 429, not logged in | `integration/test_login_throttling.py::test_lockout_after_max_failures_even_with_correct_password` |
| TC-33 | Rating requires login | Anonymous POST of a rating | Redirect to login; nothing saved | `integration/test_review_views.py::test_anonymous_user_is_sent_to_login_and_nothing_is_saved` |
| TC-34 | One rating per user per recipe | Submit rating 3, then 5 | One review with rating 5; average recalculated | `integration/test_review_views.py::test_second_submission_updates_the_single_review` |
| TC-35 | Invalid rating rejected | Missing, 0, 6, "abc", overlong comment | Error message; nothing saved | `integration/test_review_views.py::test_invalid_review_is_rejected_with_message` |
| TC-36 | Delete own review | User deletes their review | Review gone; average recalculated; others' reviews untouched | `integration/test_review_views.py::test_deleting_own_review_recalculates_rating` |
| TC-37 | Favorites add/remove | Toggle twice | Saved, then removed | `integration/test_favorites.py::test_toggle_via_form_post_redirects_back_with_message` |
| TC-38 | Favorites are private | Two users with favorites | Each sees only their own | `integration/test_favorites.py::test_favorites_page_lists_only_own_recipes` |

### 6.4 Catalog, search, details

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-39 | Catalog filters | Category, max time, min rating, combinations, sorts | Only matching recipes, in the right order | `integration/test_recipe_pages.py::test_catalog_filters` |
| TC-40 | Invalid filter values | `max_time=abc`, `min_rating=9`, ... | Ignored; page works | `integration/test_recipe_pages.py::test_catalog_ignores_invalid_filter_values` |
| TC-41 | Pagination keeps filters | Page size 2, 5 soups | Correct pages; links keep `category` and `sort` | `integration/test_recipe_pages.py::test_catalog_pagination_keeps_filters` |
| TC-42 | Search by name | "soup" | Only soups | `integration/test_recipe_pages.py::test_search_by_name` |
| TC-43 | Detail page content | Recipe with ingredients, steps, reviews | All fields shown; steps in order | `integration/test_recipe_pages.py::test_detail_page_shows_all_recipe_information` |
| TC-44 | Unknown recipe | `/recipes/does-not-exist/` | 404 page in site design | `integration/test_recipe_pages.py::test_unknown_recipe_returns_404`, `test_home_page.py::test_custom_404_page` |

### 6.5 Database and repositories

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-45 | Many-to-many recipe ↔ ingredient | Two recipes sharing "tomato" | Both reachable from the ingredient | `integration/test_database_relationships.py::test_recipe_ingredients_many_to_many` |
| TC-46 | Delete rules | Delete category with recipes; delete recipe | PROTECT error; recipe deletion cascades to lines, steps, reviews, favorites | `integration/test_database_relationships.py::test_category_with_recipes_cannot_be_deleted`, `::test_deleting_recipe_cascades_to_dependents` |
| TC-47 | Unique / check constraints | Duplicate review, rating 0 or 6, zero quantity | `IntegrityError` from the database | `integration/test_database_relationships.py::test_one_review_per_user_per_recipe`, `::test_review_rating_must_be_between_1_and_5`, `::test_ingredient_quantity_must_be_positive_or_null` |
| TC-48 | SQL injection attempt | Search for `'; DROP TABLE recipes_recipe; --` | No results; table intact | `integration/test_repositories.py::test_search_by_title_is_case_insensitive_and_safe` |
| TC-49 | Rating statistics | Ratings 5, 4, 4 | Average 4.33, count 3 | `integration/test_repositories.py::test_update_rating_stats` |
| TC-50 | Seed script idempotent | Run `seed_data` twice | 6 categories, 54 recipes (9 per category), no duplicates | `integration/test_seed_data.py::test_seed_loads_sample_data_and_is_idempotent` |

### 6.6 Security

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-51 | CSRF protection | POST without token (strict client) | 403 | `integration/test_review_views.py::test_review_form_is_csrf_protected`, `test_authentication.py::test_login_form_is_csrf_protected` |
| TC-52 | XSS escaping | Search for `<script>alert(1)</script>` | Rendered escaped | `integration/test_recipe_pages.py::test_search_output_is_html_escaped` |
| TC-53 | Open redirect | `next=https://evil.example/` on login, signup, favorites | Redirect stays on site | `integration/test_authentication.py::test_login_follows_safe_next_and_ignores_external`, `test_favorites.py::test_toggle_ignores_external_next` |
| TC-54 | Content Security Policy | Any page | Strict CSP without `unsafe-inline`; templates contain no inline scripts/styles | `integration/test_security.py::test_content_security_policy_header`, `::test_templates_have_no_inline_scripts_styles_or_handlers` |
| TC-55 | POST-only state changes | GET to review, favorite and logout endpoints | 405 | `integration/test_security.py::test_state_changing_endpoints_reject_get` |
| TC-56 | Production safety | Debug off without secret key; with key | Startup refused; secure cookies, HTTPS redirect, HSTS enabled | `integration/test_security.py::test_production_settings_refuse_to_start_without_secret_key`, `::test_production_settings_enable_https_protections` |

### 6.7 Nutrition, video tutorials and user recipes

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-57 | Nutrition and video on the recipe page | Recipe with 170 kcal, 4 / 8 / 21.5 g and a YouTube URL | Nutrition block with all four values; `youtube-nocookie.com` player embedded; "Watch on YouTube" link | `integration/test_nutrition_and_video.py::test_detail_page_shows_nutrition_and_embedded_video` |
| TC-58 | Nutrition on recipe cards | Catalog page | "170 kcal · P 4 · F 8 · C 21.5" on the card | `integration/test_nutrition_and_video.py::test_recipe_card_shows_calories_and_macros` |
| TC-59 | Only YouTube links | Vimeo link, playlist, look-alike domains, `javascript:` | Rejected | `unit/test_video.py::test_rejects_everything_else` |
| TC-60 | Implausible nutrition rejected | 6000 kcal, negative protein | `RecipeValidationError`, nothing saved | `integration/test_nutrition_and_video.py::test_factory_rejects_invalid_nutrition_or_video` |
| TC-61 | Sample data complete and consistent | Seed; compare macros with calories | Every recipe has nutrition and its own video; macros match calories within 8 % | `integration/test_nutrition_and_video.py::test_every_sample_recipe_has_nutrition_and_a_video`, `::test_sample_macros_add_up_to_the_calories` |
| TC-62 | Sharing requires login | Anonymous GET `/recipes/new/` | Redirect to login | `integration/test_recipe_submission.py::test_submit_page_requires_login` |
| TC-63 | Share a recipe | Valid form with free-text ingredients, steps, short YouTube link, nutrition | Recipe created with author, parsed quantities/units/notes, optional ingredient, steps, canonical video URL | `integration/test_recipe_submission.py::test_valid_submission_creates_complete_recipe` |
| TC-64 | Photo upload | Valid PNG; fake "image"; oversized file | Saved under `media/recipes/`; fake and oversized files rejected | `integration/test_recipe_submission.py::test_submission_with_photo_upload`, `::test_non_image_upload_is_rejected`, `::test_oversized_photo_is_rejected` |
| TC-65 | Unreadable ingredient line | "200 g" without a name on line 2 | Error naming line 2; nothing saved | `integration/test_recipe_submission.py::test_invalid_submission_shows_errors_and_saves_nothing` |
| TC-66 | Factory rules apply to user recipes | Soup with cooking time 0 | "Soups recipes need a cooking time." | `integration/test_recipe_submission.py::test_category_rule_from_factory_is_shown` |
| TC-67 | Shared recipe found by ingredient search | Submit, then search its ingredients | Recipe returned by Exact match | `integration/test_recipe_submission.py::test_submitted_recipe_is_found_by_ingredient_search` |
| TC-68 | Deletion rights | Author, another user, staff, anonymous, GET | Author and staff delete; other user 403; anonymous redirected to login; GET 405 | `integration/test_recipe_submission.py::test_author_can_delete_own_recipe`, `::test_other_users_cannot_delete`, `::test_staff_can_delete_any_recipe`, `::test_delete_requires_post_and_login` |

### 6.8 English / Russian interface

| ID | Description | Steps / input | Expected result | Test |
|---|---|---|---|---|
| TC-69 | Switch to Russian | POST `/i18n/setlang/` with `ru`, next `/recipes/?sort=newest` | Redirect to `/ru/recipes/?sort=newest`; `django_language=ru` cookie | `integration/test_i18n.py::test_switching_to_russian_redirects_to_the_same_page_in_russian` |
| TC-70 | Switch back to English from a Russian page | Open `/ru/recipes/…`, press EN | Switcher posts the English address; redirect without `/ru/` | `integration/test_i18n.py::test_switcher_posts_the_english_address_of_the_current_page`, `::test_switching_back_to_english_drops_the_prefix` |
| TC-71 | No open redirect through the switcher | next = `https://evil.example.com/` | Redirect stays on the site | `integration/test_i18n.py::test_language_switch_ignores_external_redirects` |
| TC-72 | Russian recipe page | `/ru/recipes/<slug>/` | «200 г», «по вкусу», «1 ч 30 мин», Russian headings; recipe title unchanged | `integration/test_i18n.py::test_recipe_page_in_russian_translates_units_times_and_labels` |
| TC-73 | Russian messages and errors | Add a favorite; submit an unreadable ingredient line | «… добавлен в избранное.»; «Не удалось разобрать строку 2 …» | `integration/test_i18n.py::test_flash_messages_are_translated`, `::test_form_errors_are_translated` |
| TC-74 | Russian units when sharing | «0,5 кг beet», «2 ст. л. sour cream (по желанию)», «salt по вкусу» | 0.5 kg; tbsp, optional; no quantity | `integration/test_i18n.py::test_russian_units_are_understood_when_sharing_a_recipe` |
| TC-75 | Nothing left untranslated | All `{% translate %}` / `gettext` strings in the code | Each has a Russian translation with the same placeholders; compiled `.mo` is current | `unit/test_translations.py::test_every_interface_string_has_a_russian_translation`, `::test_translations_keep_every_placeholder`, `::test_committed_mo_file_matches_the_po_file` |

## 7. Coverage

From [reports/test-coverage.txt](reports/test-coverage.txt): 99 % of 2,002
statements. The 13 lines not executed are:

* `config/settings.py` — the PostgreSQL branch and the "no secret key in debug
  mode" fallback (environment-dependent configuration);
* `apps/users/throttling.py` — a fallback for a counter expiring between two
  cache calls (a race that cannot be reproduced reliably in a test);
* two one-line helpers (`BaseRepository.list_all`, `IngredientRepository.get_by_name`)
  and one defensive adapter branch (an ingredient line that becomes empty
  after removing "to taste");
* two defensive branches of the seed fill-in step: a data-file entry with an
  invalid video link, and `RecipeRepository.fill_missing_fields` for a title
  that no longer exists.

`config/wsgi.py`, `config/asgi.py` (server entry points) and migrations are
excluded from measurement.

## 8. Bandit security analysis

Command: `bandit -c pyproject.toml -r apps config` (tests and migrations are
excluded in `pyproject.toml`: tests use `assert` by design).

Result ([reports/bandit.txt](reports/bandit.txt)): **No issues identified**;
0 Low, 0 Medium, 0 High; no findings suppressed with `# nosec`.

Bandit has reported no issues at any point since it was set up in Stage 1,
because the patterns it looks for were avoided from the start. Security risks
identified during development and how they were addressed:

| Risk | How it was found | How it was addressed |
|---|---|---|
| Hard-coded `SECRET_KEY` in the settings file generated by Django (would match Bandit rule B105) | Stage 1 setup review | Replaced immediately in Stage 1: read from environment / `.env`; refuse to start without it in production |
| Sample reviewers would need passwords in source code (Bandit rule B106) | Stage 2 design | Sample users get *unusable* passwords |
| `next` parameter could redirect to other sites (open redirect) | Stage 5 design | Validated with `url_has_allowed_host_and_scheme`; tested |
| Unlimited login attempts (password guessing) | Stage 7 security review | Lockout per IP + username; tested |
| Ratings could become stale when reviews were deleted in the admin or by cascade | Stage 5 review | `post_delete` signal publishes `RatingDeleted` to the observers (Stage 7); tested |
| Inline `style` attributes prevented a strict Content Security Policy | Stage 7 security review | Replaced by `data-fill` + CSS; CSP without `unsafe-inline`; a test scans all templates |
