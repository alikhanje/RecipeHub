# RecipeHub — Smart Cooking Website

RecipeHub is a recipe discovery website built with **Python 3.12+ and Django**.
Users can browse popular dishes, search recipes by name, filter a catalog by
category, time and rating, and — the main feature — **find recipes that match
the ingredients they already have**, with a match percentage and a list of
what is missing. Every recipe shows approximate calories, protein, fat and
carbs per serving and an embedded YouTube video tutorial. Registered users can
rate and review recipes, save favorites and share their own recipes. The
interface is available in **English and Russian** (EN / RU switch in the header).

The project was developed for the university course on **Design Patterns** and
implements all five required patterns (Factory Method, Singleton, Adapter,
Observer, Strategy) in real application logic, plus a Repository-based data
access layer, 473 automated tests (99 % coverage) and Bandit security analysis.

![Home page](docs/screenshots/home.jpg)

| Ingredient search | Recipe catalog |
|---|---|
| ![What can I cook?](docs/screenshots/ingredient-search.jpg) | ![Catalog](docs/screenshots/catalog.jpg) |

---

## Contents

1. [Features](#features)
2. [Technology stack](#technology-stack)
3. [Installation and run instructions](#installation-and-run-instructions)
4. [Configuration](#configuration)
5. [Useful commands](#useful-commands)
6. [Project structure](#project-structure)
7. [Design patterns](#design-patterns)
8. [Testing and security](#testing-and-security)
9. [Documentation](#documentation)

---

## Features

| Area | What it does |
|---|---|
| Home page | Hero with ingredient search, popular recipes ranked by rating, food categories, quick-start ingredient sets |
| Ingredient search ("What can I cook?") | Enter several ingredients (chips with autocomplete); choose **Exact**, **Partial** or **Best** match; results sorted by match percentage with *You have* / *Missing* lists |
| Recipe catalog | Six categories (Main Courses, Soups, Salads, Appetizers, Desserts, Breakfast); filter by category, cooking time and rating; sorting; pagination |
| Search | Find recipes by name (header search box on every page) |
| Recipe details | Photo, description, ingredients with quantities, numbered steps, prep / cook / total time, category, **nutrition per serving** (calories, protein, fat, carbs), **YouTube video tutorial**, average rating, reviews, related recipes |
| Recipe cards | Photo, name, rating, cooking time and calories / protein / fat / carbs |
| Accounts | Sign up, log in, log out; brute-force protection on login |
| Ratings and reviews | One rating per user per recipe (editable and deletable); averages update automatically |
| Favorites | Save / remove recipes (works with and without JavaScript); "My favorites" page |
| Share a recipe | Logged-in users publish their own recipes (ingredients, steps, photo upload, YouTube link, nutrition); "My recipes" page; authors (and staff) can delete their recipes |
| Data import | Import recipes from JSON or CSV files (`import_recipes` command) |
| Languages | English and Russian interface (menus, buttons, forms, messages, units, categories) with an **EN / RU** switch; Russian pages live under `/ru/` and the choice is remembered. Recipe content (titles, steps, ingredient names) stays in English |

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.12+ (developed on 3.14) |
| Framework | Django 6.1 (ORM, auth, forms, templates, built-in CSP) |
| Database | SQLite (development); PostgreSQL supported through configuration only |
| Frontend | Django templates, HTML5, custom CSS3 (no framework), small vanilla JavaScript |
| Testing | pytest, pytest-django, pytest-cov |
| Security analysis | Bandit |

Third-party Python packages and why they are needed:

| Package | Purpose |
|---|---|
| `Django` | Web framework and ORM |
| `Pillow` | Required by Django `ImageField` (uploaded recipe photos) |
| `python-dotenv` | Loads settings from a local `.env` file, keeping secrets out of code |
| `pytest`, `pytest-django` | Test runner with Django integration |
| `pytest-cov` | Test coverage report |
| `bandit` | Static security analysis of the Python code |

---

## Installation and run instructions

### Prerequisites

* Python **3.12 or newer** (`python --version` or, on Windows, `py --version`)
* Internet access for the first `pip install` (and to display recipe photos,
  which are loaded from Unsplash; without internet, local placeholder images are shown)

### 1. Get the code and open a terminal in the project folder

```bash
cd cookingsite
```

### 2. Create and activate a virtual environment

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run `Activate.ps1` ("running scripts is disabled"),
run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or skip
activation and use `.venv\Scripts\python` instead of `python` in the commands below.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install the dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Create the configuration file

Copy `.env.example` to `.env`, then put a random secret key into it.

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

macOS / Linux:

```bash
cp .env.example .env
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

Open `.env` and replace `change-me` in `DJANGO_SECRET_KEY=change-me` with the
printed value. (`DJANGO_DEBUG=true` is already set for local development.)

### 5. Create the database and load the sample data

```bash
python manage.py migrate
python manage.py seed_data
```

`seed_data` loads 6 categories and 54 recipes (9 per category) with photos,
video tutorials, nutrition values, ingredients, steps and sample ratings. It can
be run again at any time without creating duplicates.

### 6. (Optional) Create an administrator account

```bash
python manage.py createsuperuser
```

The staff back office is then available at <http://127.0.0.1:8000/admin/>
(in English only). The same account can also log in on the site itself.

### 7. Start the development server

```bash
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in your browser. The Russian version is at
<http://127.0.0.1:8000/ru/>, or use the **EN / RU** switch in the header.
Stop the server with `Ctrl+C`.

### 8. Run the tests

```bash
python -m pytest
```

---

## Configuration

All environment-specific settings are read from environment variables (or the
`.env` file). See [`.env.example`](.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_DEBUG` | `false` | `true` for local development only |
| `DJANGO_SECRET_KEY` | — | **Required** when debug is off; the app refuses to start without it |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names |
| `DB_ENGINE` | `sqlite` | `sqlite` or `postgresql` |
| `DB_NAME` | `db.sqlite3` | Database file (SQLite) or database name (PostgreSQL) |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | — | PostgreSQL connection |

**Switching to PostgreSQL** needs no code changes: install the driver
(`pip install "psycopg[binary]"`), set `DB_ENGINE=postgresql` and the `DB_*`
variables, then run `python manage.py migrate` and `python manage.py seed_data`.

Business settings (popular list size, default matching strategy, login lockout,
...) have defaults in `apps/core/config.py` and can be overridden in
`RECIPEHUB` in `config/settings.py`; invalid values stop the app at startup.

When `DJANGO_DEBUG` is off, secure cookies, HTTPS redirect and HSTS are enabled
automatically.

---

## Useful commands

| Command | Purpose |
|---|---|
| `python manage.py runserver` | Start the development server |
| `python manage.py seed_data` | Load / refresh the sample data (idempotent) |
| `python manage.py import_recipes data/examples/recipes_import.csv` | Import recipes from a CSV or JSON file (Adapter + Factory Method) |
| `python manage.py compiletranslations` | Compile `locale/*/LC_MESSAGES/django.po` into `.mo` after editing a translation |
| `python -m pytest` | Run all tests |
| `python -m pytest -m unit` / `-m integration` | Run only unit or only integration tests |
| `python -m pytest --cov` | Tests with coverage report |
| `bandit -c pyproject.toml -r apps config` | Security analysis |
| `python manage.py check --deploy` | Django production readiness checks (with debug off) |

---

## Project structure

```
cookingsite/
├── manage.py
├── requirements.txt           dependencies
├── pyproject.toml             pytest, coverage and Bandit configuration
├── .env.example               configuration template
├── config/                    Django project: settings, root URLs, WSGI/ASGI
├── apps/
│   ├── core/                  shared code: home page, configuration Singleton,
│   │   ├── patterns/            Singleton & Observer building blocks
│   │   ├── config.py            ConfigurationService (Singleton)
│   │   ├── repositories.py      BaseRepository (data access layer)
│   │   └── templatetags/        star rating, time formatting, pagination helpers
│   ├── recipes/               recipes, categories, catalog, search, details
│   │   ├── factories.py         Factory Method (one factory per category)
│   │   ├── adapters.py          Adapter (JSON / CSV import)
│   │   ├── dto.py               internal RecipeData structure
│   │   ├── repositories.py      Recipe / Category repositories
│   │   ├── services.py          import service, query service
│   │   └── management/commands/ seed_data, import_recipes
│   ├── ingredients/           ingredient dictionary, autocomplete endpoint
│   ├── recommendations/       Strategy (exact / partial / best match) + service
│   ├── reviews/               ratings & reviews, events, observers, signal bridge
│   └── users/                 custom User, auth views, favorites, login throttling
├── templates/                 base layout, partials, error pages
├── static/                    css/main.css, js/, img/ (placeholders, favicon)
├── data/                      sample_recipes.json, examples/recipes_import.csv
├── locale/ru/LC_MESSAGES/     Russian translation: django.po (text) + django.mo (compiled)
├── tests/
│   ├── unit/                  fast tests without HTTP
│   └── integration/           HTTP -> view -> service -> database
└── docs/                      technical documentation (see below)
```

Every app follows the same layering: **views** (thin) → **services** (business
logic, design patterns) → **repositories** (all database queries) → **models**.
Details: [docs/architecture.md](docs/architecture.md).

---

## Design patterns

| Pattern | Used for | Code |
|---|---|---|
| **Factory Method** | Creating recipes with category-specific rules and defaults | `apps/recipes/factories.py` |
| **Singleton** (thread-safe) | One shared, validated configuration service | `apps/core/patterns/singleton.py`, `apps/core/config.py` |
| **Adapter** | Converting external JSON / CSV recipe data into the internal format | `apps/recipes/adapters.py` |
| **Observer** | Reacting to rating events: recalculate averages, refresh cache, audit log | `apps/core/patterns/observer.py`, `apps/reviews/observers.py` |
| **Strategy** | Interchangeable ingredient-matching algorithms (exact / partial / best) | `apps/recommendations/strategies.py` |

Problem, motivation, participants, code example and UML class diagram for each
pattern: **[docs/design-patterns.md](docs/design-patterns.md)**.

---

## Testing and security

* **473 automated tests** — 151 unit tests and 322 integration tests — covering
  all five design patterns, the recommendation algorithm, registration and
  authentication, ratings, favorites, user-submitted recipes, nutrition and
  video tutorials, the English / Russian interface, database relationships
  and constraints, repositories, views, security headers and access rules.
* **Coverage: 99 %** of application code ([report](docs/reports/test-coverage.txt)).
* **Bandit: no issues** at any severity, no `# nosec` exceptions ([report](docs/reports/bandit.txt)).
* Security measures: Django ORM only (no raw SQL), CSRF protection, POST-only
  state changes, open-redirect protection, login lockout, validated image
  uploads, only the author can delete a shared recipe, strict Content
  Security Policy, secure cookies and HSTS in production, password validation.

Details and the test case list: [docs/testing.md](docs/testing.md).

---

## Documentation

| Document | Contents |
|---|---|
| [docs/requirements.md](docs/requirements.md) | Functional and non-functional requirements, use cases |
| [docs/architecture.md](docs/architecture.md) | Architecture, layers, apps, request flow, key decisions |
| [docs/database.md](docs/database.md) | Database structure, ER diagram, constraints, repositories |
| [docs/design-patterns.md](docs/design-patterns.md) | The five design patterns with UML class diagrams |
| [docs/testing.md](docs/testing.md) | Test strategy, test cases, coverage, Bandit results |
| [docs/risks-and-limitations.md](docs/risks-and-limitations.md) | Known risks, limitations and possible improvements |
| [docs/team-roles.md](docs/team-roles.md) | Division of work between the two team members |

Recipe photos: [Unsplash](https://unsplash.com) (Unsplash License).
