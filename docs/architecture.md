# RecipeHub — Project Architecture

## 1. Overview

RecipeHub is a server-rendered Django web application. The browser receives
complete HTML pages built from Django templates; a small amount of JavaScript
only *enhances* pages (ingredient chips, saving favorites without a reload,
image fallback) — every feature also works without JavaScript.

```mermaid
flowchart LR
    B[Browser] -- HTTP --> MW[Django middleware<br/>security headers, CSP, CSRF,<br/>sessions, authentication]
    MW --> U[URL routing<br/>config/urls.py + app urls.py]
    U --> V[Views<br/>thin, per app]
    V --> F[Forms<br/>input validation]
    V --> S[Services<br/>business logic + design patterns]
    S --> R[Repositories<br/>data access layer]
    R --> ORM[Django ORM]
    ORM --> DB[(SQLite / PostgreSQL)]
    S --> C[(Cache<br/>popular recipes,<br/>login attempts)]
    V --> T[Templates + static CSS/JS]
    T --> B
```

## 2. Layers

| Layer | Responsibility | Rules | Examples |
|---|---|---|---|
| **Templates / static** | Presentation (HTML, CSS, JS) | No business logic; output auto-escaped; no inline scripts or styles (CSP) | `templates/`, `apps/*/templates/`, `static/` |
| **Views** | Handle HTTP: read the request, validate it with a form, call a service, render a template or redirect | Thin; never query the database directly | `apps/recipes/views.py` |
| **Forms** | Validate all user input (query strings and POST data) | Invalid values are rejected or ignored before reaching services | `apps/recipes/forms.py`, `apps/users/forms.py` |
| **Services** | Business rules and use cases; this is where the design patterns live | Independent of HTTP; receive repositories by constructor injection | `RecipeQueryService`, `RecipeImportService`, `ReviewService`, `FavoriteService`, `RecommendationService` |
| **Repositories** | All database access (queries, joins, aggregates) | Only layer that builds ORM queries; ORM = parameterized SQL | `RecipeRepository`, `IngredientRepository`, ... |
| **Models** | Tables, relationships, constraints, small model-level helpers | Constraints enforced in the database | `apps/*/models.py` |

Why this layering? Each part can be understood, changed and tested on its
own: services are tested without HTTP, views with Django's test client,
repositories against a real test database. Swapping the database (SQLite →
PostgreSQL) affects none of the layers above the ORM.

## 3. Django apps

| App | Responsibility | Main modules |
|---|---|---|
| `core` | Shared building blocks: home page, configuration Singleton, Singleton/Observer base classes, base repository, template tags, utilities | `config.py`, `patterns/`, `repositories.py`, `views.py`, `templatetags/`, `translations.py` (.po → .mo compiler), `i18n_extract.py` |
| `recipes` | Categories, recipes, ingredient lines, steps; catalog, search, detail pages; recipe creation (Factory Method) and import (Adapter) | `models.py`, `factories.py`, `adapters.py`, `dto.py`, `repositories.py`, `services.py`, `views.py`, `management/commands/` |
| `ingredients` | Ingredient dictionary (normalized names, pantry staples); autocomplete JSON endpoint | `models.py`, `repositories.py`, `views.py` |
| `recommendations` | Ingredient-based recommendations (Strategy) and the "What can I cook?" page | `strategies.py`, `services.py`, `forms.py`, `views.py` |
| `reviews` | Ratings and reviews; rating events and observers; signal bridge | `models.py`, `events.py`, `observers.py`, `signals.py`, `services.py`, `views.py` |
| `users` | Custom user model, registration, login/logout, favorites, login throttling | `models.py`, `forms.py`, `services.py`, `throttling.py`, `views.py` |

Dependencies point in one direction: `recommendations` and `reviews` use
`recipes`; everything may use `core`; `core` depends on no other app (except
the home view, which uses the recipes query service).

## 4. Request flows

### 4.1 Ingredient search ("What can I cook?")

```mermaid
sequenceDiagram
    actor User
    participant View as recommendations.views
    participant Form as IngredientSearchForm
    participant Svc as RecommendationService (Context)
    participant Strat as MatchStrategy
    participant IRepo as IngredientRepository
    participant RRepo as RecipeRepository

    User->>View: GET /what-can-i-cook/?ingredients=eggs, milk&strategy=best
    View->>Form: validate
    View->>Svc: RecommendationService(get_strategy("best")).recommend(...)
    Svc->>IRepo: find_by_names(names + singular/plural variants)
    Svc->>RRepo: find_candidates_by_ingredients(ids)
    Svc->>Svc: analyze each recipe (matched, missing, %)
    Svc->>Strat: select(matches)
    Strat-->>Svc: filtered + ranked matches
    Svc-->>View: RecommendationResult
    View-->>User: HTML with match bars, "You have" / "Missing"
```

The whole search uses three SQL queries regardless of how many recipes exist
(verified by a test).

### 4.2 Submitting a rating

```mermaid
sequenceDiagram
    actor User
    participant View as reviews.views.submit_review
    participant Svc as ReviewService
    participant Repo as ReviewRepository
    participant EM as EventManager (Subject)
    participant O1 as RatingRecalculationObserver
    participant O2 as PopularRecipesCacheObserver
    participant O3 as RatingAuditLogObserver

    User->>View: POST /reviews/<slug>/ (rating, comment, CSRF token)
    View->>View: login required, ReviewForm validation
    View->>Svc: submit_review(user, recipe, 4, "...")
    Svc->>Repo: save_review (create or update)
    Svc->>EM: notify(RatingSubmitted)
    EM->>O1: update -> recalculate average_rating, rating_count
    EM->>O2: update -> clear popular-recipes cache
    EM->>O3: update -> write audit log
    View-->>User: redirect to recipe + success message
```

Saving and all observer updates run in one database transaction: if any
step fails, nothing is saved.

## 5. Key design decisions

| Decision | Reason |
|---|---|
| Server-rendered templates, no SPA framework | Simple to build, test and secure; fast first page load; meets the "separate frontend from backend logic" requirement through the template/service split |
| Custom `User` model from the first migration | Django's recommendation; changing later is very difficult |
| Denormalized `average_rating` / `rating_count` on `Recipe` | Popular lists and rating filters become simple indexed queries; consistency guaranteed by the Observer chain and the delete signal bridge |
| Normalized ingredient names (lower case, single spaces) | Makes ingredient matching reliable ("Tomato" = " tomato ") |
| Pantry staples (`is_staple`) and optional ingredients (`is_optional`) | Realistic matching: salt and garnishes are never reported as "missing" |
| Business settings in a validated Singleton | One source of truth with defaults; misconfiguration fails at startup |
| Configuration via environment variables | Secrets stay out of code; same code for development and production; database switch without code changes |
| Progressive enhancement for JavaScript | Works without JS, accessible, and lets the strict CSP forbid inline scripts |
| Recipe photos linked from Unsplash + local placeholders | No large binary files in the repository; graceful fallback when offline |
| Interface translated with Django i18n; English at `/…`, Russian at `/ru/…` (`i18n_patterns`, `prefix_default_language=False`) | Every page has a stable address per language (shareable, testable); English URLs did not change. The EN / RU switch posts to Django's `set_language` view with the page's English address (`default_language_path` tag), so it works in both directions |
| Only the interface is translated, not recipe content | Recipes, ingredient names and the matching algorithm stay one shared English data set; translating content would need translated fields for every recipe and ingredient |
| Own small `.po` → `.mo` compiler (`compiletranslations`) | Django's `compilemessages` needs GNU gettext, which is usually missing on Windows; the compiled `.mo` is committed and tests check it is current and complete |
| No plural forms in translated text ("Recipes found: 5" / «Найдено рецептов: 5») | Russian has three plural forms; phrasing counts this way keeps the translation simple and always correct |

## 6. Extension points

| To add ... | Do this | Code that does **not** change |
|---|---|---|
| A new recipe category | Create the Category, add a `RecipeFactory` subclass and register it in `RecipeFactoryProvider` | Import service, submission service, seed command, views |
| A new import format (e.g. XML) | Write a `RecipeSource` adapter and add its file extension to `ADAPTERS_BY_EXTENSION` | Import service, factories |
| A new reaction to ratings (e.g. e-mail the author) | Write an `Observer` and subscribe it in `register_observers` | `ReviewService`, views |
| A new matching algorithm | Write a `MatchStrategy` with `@register_strategy` | `RecommendationService`; the form shows it automatically |
| A different database | Set `DB_ENGINE` and `DB_*` environment variables | All application code |
| A new interface language | Add it to `LANGUAGES`, create `locale/<code>/LC_MESSAGES/django.po`, run `compiletranslations` | Templates, views, URLs |

## 7. Security architecture (summary)

| Threat | Protection |
|---|---|
| SQL injection | Django ORM only; no raw SQL (checked by code search and Bandit) |
| Cross-site scripting | Template auto-escaping; strict CSP (`script-src 'self'`, no inline scripts/styles) |
| CSRF | Django CSRF middleware; every form has a token; state changes are POST-only |
| Clickjacking | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'` |
| Brute-force login | Lockout after 5 failures per IP + username for 15 minutes |
| Open redirect | `next` URLs validated with `url_has_allowed_host_and_scheme` (login, favorites and Django's language switch) |
| Unauthorized actions | Login required for ratings and favorites; users can only change their own data; admin is staff-only |
| Unsafe file uploads | Only real images (checked by Pillow), at most 5 MB, stored with sanitized names under `media/recipes/`; login required |
| Malicious embedded content | Only YouTube video links accepted and normalized; CSP `frame-src` allows only `youtube-nocookie.com` |
| Deleting other users' recipes | Only the author or staff may delete; others get HTTP 403 |
| Weak passwords | Django password validators (length, common passwords, similarity, numeric) |
| Secret leakage / unsafe production config | Secrets from environment; app refuses to start without a secret key when debug is off; secure cookies, HTTPS redirect and HSTS in production |

Details and tests: [testing.md](testing.md); remaining risks:
[risks-and-limitations.md](risks-and-limitations.md).
