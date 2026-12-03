# RecipeHub — Design Patterns

RecipeHub implements the five patterns required by the Technical
Specification. Each one is used by real application code (imports, seeding,
ratings, recommendations), not as an isolated example, and each has its own
automated tests.

| Pattern | Type | Used for | Implementation | Tests |
|---|---|---|---|---|
| Factory Method | Creational | Creating recipes according to their category | `apps/recipes/factories.py` | `tests/integration/test_factory_method.py` |
| Singleton | Creational | One shared, thread-safe configuration service | `apps/core/patterns/singleton.py`, `apps/core/config.py` | `tests/unit/test_singleton.py` |
| Adapter | Structural | Importing recipes from external JSON / CSV | `apps/recipes/adapters.py` | `tests/unit/test_adapters.py`, `tests/integration/test_recipe_import.py` |
| Observer | Behavioral | Reacting to new / changed ratings | `apps/core/patterns/observer.py`, `apps/reviews/observers.py` | `tests/unit/test_observer.py`, `tests/integration/test_rating_observers.py` |
| Strategy | Behavioral | Ingredient-based recommendation algorithms | `apps/recommendations/strategies.py`, `apps/recommendations/services.py` | `tests/unit/test_strategies.py`, `tests/integration/test_recommendations.py` |

How they work together during a data import:

```mermaid
flowchart LR
    F[JSON / CSV file] -->|Adapter| D[RecipeData]
    D --> S[RecipeImportService]
    S -->|Factory Method| R[(Recipe saved)]
    C[ConfigurationService<br/>Singleton] -.settings.-> S
    U[User rates recipe] --> RS[ReviewService]
    RS -->|Observer: RatingSubmitted| O1[Recalculate rating]
    RS --> O2[Clear popular cache]
    RS --> O3[Audit log]
    I[User's ingredients] --> RC[RecommendationService]
    RC -->|Strategy| M[Ranked matches]
```

---

## 1. Factory Method (creational)

**Problem.** Recipes in different categories follow different rules. Soups
and main courses must have a cooking time, but salads need not. Desserts
usually serve 8, breakfasts 2. Without a pattern, every place that creates
recipes (seeding, file import, future admin tools) would repeat
`if category == ...` checks.

**Why this pattern.** Factory Method keeps the shared creation algorithm in
one place: validate → build → save → add ingredients and steps, all in one
transaction. Only the "build the recipe object" step is delegated to
category-specific subclasses. Adding a category means adding one factory
class. Client code does not change.

**Participants.**

| Role | Class |
|---|---|
| Creator | `RecipeFactory`: `create()` is the template operation; `create_recipe()` is the abstract factory method |
| Concrete creators | `MainCourseFactory`, `SoupFactory`, `SaladFactory`, `AppetizerFactory`, `DessertFactory`, `BreakfastFactory` |
| Product | `Recipe` (Django model) |
| Factory lookup | `RecipeFactoryProvider.get_factory(category_slug)` |
| Clients | `RecipeImportService` (used by `seed_data` and `import_recipes`) and `RecipeSubmissionService` (recipes shared by users on the website) |

**Location.** `apps/recipes/factories.py`

**Example.**

```python
from apps.recipes.factories import RecipeFactoryProvider

factory = RecipeFactoryProvider.get_factory("soups")   # -> SoupFactory
recipe = factory.create(recipe_data)
# SoupFactory rejects recipes without cooking time and defaults to 6 servings.
```

**UML class diagram.**

```mermaid
classDiagram
    class RecipeFactory {
        <<abstract>>
        +category_slug: str
        +requires_cooking: bool
        +create(data: RecipeData) Recipe
        +validate(data: RecipeData)
        +create_recipe(data, category)* Recipe
    }
    class MainCourseFactory { +create_recipe(data, category) Recipe }
    class SoupFactory { +create_recipe(data, category) Recipe }
    class SaladFactory { +create_recipe(data, category) Recipe }
    class AppetizerFactory { +create_recipe(data, category) Recipe }
    class DessertFactory { +create_recipe(data, category) Recipe }
    class BreakfastFactory { +create_recipe(data, category) Recipe }
    class RecipeFactoryProvider {
        +get_factory(category_slug) RecipeFactory
        +supported_categories() list
    }
    class Recipe { <<product>> }
    class RecipeImportService { <<client>> +import_from(source) ImportReport }
    class RecipeSubmissionService { <<client>> +submit(user, data, image) Recipe }

    RecipeFactory <|-- MainCourseFactory
    RecipeFactory <|-- SoupFactory
    RecipeFactory <|-- SaladFactory
    RecipeFactory <|-- AppetizerFactory
    RecipeFactory <|-- DessertFactory
    RecipeFactory <|-- BreakfastFactory
    RecipeFactory ..> Recipe : creates
    RecipeFactoryProvider ..> RecipeFactory : returns
    RecipeImportService --> RecipeFactoryProvider
    RecipeSubmissionService --> RecipeFactoryProvider
```

---

## 2. Singleton (creational)

**Problem.** Several parts of the application need the same business
settings: how many popular recipes to show, the default matching strategy,
the import size limit, and so on. These must be read once, validated, and be
identical everywhere. Under a multi-threaded server, two threads must never
end up with two different configuration objects.

**Why this pattern.** A Singleton guarantees exactly one instance, created
lazily on first use. The thread-safe version uses *double-checked locking*:
a fast unlocked check, then a second check while holding a lock. It is not
used for database access: all queries still go through Django ORM.

**Participants.**

| Role | Class |
|---|---|
| Singleton mechanism | `SingletonMeta` (metaclass with a `threading.Lock`) |
| Singleton | `ConfigurationService` |
| Value object | `AppSettings`: a frozen dataclass of defaults, overridden by `settings.RECIPEHUB` |
| Clients | `RecipeQueryService`, `RecommendationService`, `PartialMatchStrategy`, `get_strategy`, adapters (`_read_text` size limit) |

**Location.** `apps/core/patterns/singleton.py`, `apps/core/config.py`

**Example.**

```python
from apps.core.config import ConfigurationService, get_config

ConfigurationService() is ConfigurationService()   # True
limit = get_config().popular_recipes_limit         # 8 unless overridden
```

**UML class diagram.**

```mermaid
classDiagram
    class SingletonMeta {
        <<metaclass>>
        -_instances: dict
        -_lock: Lock
        +__call__(*args) object
    }
    class ConfigurationService {
        -_settings: AppSettings
        -_lock: Lock
        +settings: AppSettings
        +reload() AppSettings
    }
    class AppSettings {
        <<frozen dataclass>>
        +popular_recipes_limit: int
        +default_match_strategy: str
        +assume_staples_available: bool
        +partial_match_min_percent: int
        +max_search_ingredients: int
        +import_max_file_bytes: int
    }
    SingletonMeta <|.. ConfigurationService : metaclass
    ConfigurationService --> AppSettings : holds
```

---

## 3. Adapter (structural)

**Problem.** Recipes come from external formats RecipeHub does not control.
A JSON export may use keys such as `prep_time`, units like `"grams"` and
category names like `"Dessert"`. A CSV spreadsheet may hold all ingredients
as free text in one cell: `"200 g flour; 2 eggs, beaten; salt"`. The import
logic should not depend on any of these formats.

**Why this pattern.** The Adapter translates each external interface into the
one the application expects: the *Target* `RecipeSource.get_recipes()`
returns internal `RecipeData` objects. The import service only knows the
Target. A new format, such as XML or a web API, needs only a new adapter.

**Participants.**

| Role | Class |
|---|---|
| Target | `RecipeSource` (abstract) |
| Adapters | `JsonRecipeAdapter`, `CsvRecipeAdapter` |
| Adaptees | A parsed JSON document, or CSV text, in the external layout |
| Internal data structure | `RecipeData`, `IngredientLine` (`apps/recipes/dto.py`) |
| Client | `RecipeImportService` |

Translation work done by the adapters includes:
- category aliases ("Main Course" → `main-courses`);
- unit aliases ("tablespoons" → `tbsp`);
- quantities ("1 1/2" → 1.50);
- free-text ingredient lines ("2 tbsp parsley, chopped (optional)");
- reporting broken rows without stopping the import.

**Location.** `apps/recipes/adapters.py`; management command
`python manage.py import_recipes <file.json|file.csv>`; example file
`data/examples/recipes_import.csv`.

**Example.**

```python
from apps.recipes.adapters import adapter_for_file
from apps.recipes.services import RecipeImportService

source = adapter_for_file("data/examples/recipes_import.csv")  # -> CsvRecipeAdapter
report = RecipeImportService().import_from(source)
print(report.summary)  # "3 created, 0 skipped (already exist), 0 error(s)"
```

**UML class diagram.**

```mermaid
classDiagram
    class RecipeSource {
        <<interface>>
        +errors: list~str~
        +get_recipes()* list~RecipeData~
    }
    class JsonRecipeAdapter {
        -_items: list
        +from_text(text)$ JsonRecipeAdapter
        +from_file(path)$ JsonRecipeAdapter
        +get_recipes() list~RecipeData~
    }
    class CsvRecipeAdapter {
        -_text: str
        +from_file(path)$ CsvRecipeAdapter
        +get_recipes() list~RecipeData~
    }
    class ExternalJsonDocument { <<adaptee>> }
    class ExternalCsvText { <<adaptee>> }
    class RecipeData { <<internal DTO>> }
    class RecipeImportService { <<client>> +import_from(source: RecipeSource) ImportReport }

    RecipeSource <|.. JsonRecipeAdapter
    RecipeSource <|.. CsvRecipeAdapter
    JsonRecipeAdapter --> ExternalJsonDocument : wraps
    CsvRecipeAdapter --> ExternalCsvText : wraps
    RecipeSource ..> RecipeData : produces
    RecipeImportService --> RecipeSource
```

---

## 4. Observer (behavioral)

**Problem.** When a user submits a rating, several things must happen:
1. The recipe's average rating and rating count must be recalculated.
2. The cached "popular recipes" list must be refreshed so the ranking is current.
3. An audit log entry should be written.

If the rating code called each of these directly, it would depend on all of
them, and every new reaction would mean editing it.

**Why this pattern.** With Observer, the publisher (`ReviewService`) only
announces a `RatingSubmitted` event. Observers subscribe once at startup in
`ReviewsConfig.ready()` and react on their own. Observers run in subscription
order inside the same database transaction as the review. If one fails, the
review is rolled back, so data is never half-updated.

**Participants.**

| Role | Class |
|---|---|
| Subject | `EventManager` (`subscribe`, `unsubscribe`, `notify`) |
| Observer | `Observer` (abstract `update(event)`) |
| Events | `Event` → `RatingSubmitted(recipe_id, user_id, rating, is_new)`, `RatingDeleted(recipe_id, user_id)` |
| Concrete observers | `RatingRecalculationObserver`, `PopularRecipesCacheObserver`, `RatingAuditLogObserver` (each subscribed to both events) |
| Publishers | `ReviewService.submit_review()` publishes `RatingSubmitted`; a `post_delete` signal bridge (`apps/reviews/signals.py`) publishes `RatingDeleted` for every deletion: on the site, in the admin, or by cascade when a user is deleted |

**Location.** `apps/core/patterns/observer.py`, `apps/reviews/events.py`,
`apps/reviews/observers.py`, `apps/reviews/services.py`, `apps/reviews/signals.py`,
`apps/reviews/apps.py`

**Example.**

```python
from apps.reviews.services import ReviewService

ReviewService().submit_review(user, recipe, rating=5, comment="Delicious!")
# -> Review saved, recipe.average_rating recalculated,
#    popular-recipes cache cleared, audit log written.
```

**UML class diagram.**

```mermaid
classDiagram
    class EventManager {
        -_observers: dict~type, list~Observer~~
        +subscribe(event_type, observer)
        +unsubscribe(event_type, observer)
        +notify(event: Event)
    }
    class Observer {
        <<interface>>
        +update(event: Event)*
    }
    class Event { <<dataclass>> }
    class RatingSubmitted {
        +recipe_id: int
        +user_id: int
        +rating: int
        +is_new: bool
    }
    class RatingDeleted {
        +recipe_id: int
        +user_id: int
    }
    class RatingRecalculationObserver { +update(event) }
    class PopularRecipesCacheObserver { +update(event) }
    class RatingAuditLogObserver { +update(event) }
    class ReviewService {
        <<publisher>>
        +submit_review(user, recipe, rating, comment) Review
        +delete_review(user, recipe) bool
    }
    class ReviewDeleteSignalBridge {
        <<publisher>>
        +publish_rating_deleted(instance)
    }

    Event <|-- RatingSubmitted
    Event <|-- RatingDeleted
    ReviewDeleteSignalBridge --> EventManager : publishes RatingDeleted
    Observer <|.. RatingRecalculationObserver
    Observer <|.. PopularRecipesCacheObserver
    Observer <|.. RatingAuditLogObserver
    EventManager o-- Observer : notifies
    ReviewService --> EventManager : publishes RatingSubmitted
    RatingRecalculationObserver ..> RecipeRepository : update_rating_stats()
    PopularRecipesCacheObserver ..> RecipeQueryService : invalidate_popular_cache()
```

---

## 5. Strategy (behavioral)

**Problem.** "Find recipes for my ingredients" has several useful meanings:
- what I can cook *right now*;
- what I can *almost* cook;
- everything, ranked by how well it fits.

Putting all variants into one function with flags makes it long, hard to
test and hard to extend.

**Why this pattern.** The shared work is done once by the Context,
`RecommendationService`:
- parse and normalize the input;
- resolve ingredient names, including plurals;
- load the candidate recipes;
- compute each recipe's matched and missing ingredients and its match percentage.

Only the final step, "which matches to show and in what order", is
delegated to an interchangeable `MatchStrategy`. Strategies can be switched
at runtime with `set_strategy()`, chosen by key with `get_strategy("exact")`,
or added with `@register_strategy`, without changing the service.

**Match percentage** = matched required ingredients ÷ all required
ingredients × 100. Optional ingredients (garnishes) and pantry staples
(salt, black pepper, water) are never counted as missing. The staples rule
is controlled by the `assume_staples_available` setting.

**Participants.**

| Role | Class |
|---|---|
| Strategy | `MatchStrategy` (abstract `select(matches)`) |
| Concrete strategies | `ExactMatchStrategy` (only complete recipes), `PartialMatchStrategy` (incomplete but ≥ configured %, fewest missing first), `BestMatchStrategy` (all, ranked by %) |
| Context | `RecommendationService` |
| Data | `RecipeMatch` (recipe, matched, missing, `match_percent`), `RecommendationResult` |
| Registry | `register_strategy`, `get_strategy`, `available_strategies` |

**Location.** `apps/recommendations/strategies.py`, `apps/recommendations/services.py`

**Example.**

```python
from apps.recommendations.services import RecommendationService
from apps.recommendations.strategies import ExactMatchStrategy, get_strategy

service = RecommendationService(get_strategy("best"))
result = service.recommend("eggs, milk, butter, flour")
for match in result.matches:
    print(match.title, match.match_percent, match.missing)
# Classic French Omelette 100 ()
# Fluffy Pancakes 67 ('sugar', 'baking powder')
# Moist Banana Bread 50 ('banana', 'sugar', 'baking soda') ...

service.set_strategy(ExactMatchStrategy())   # switch algorithm at runtime
```

**UML class diagram.**

```mermaid
classDiagram
    class MatchStrategy {
        <<interface>>
        +key: str
        +label: str
        +select(matches: list~RecipeMatch~)* list~RecipeMatch~
    }
    class ExactMatchStrategy { +select(matches) list }
    class PartialMatchStrategy {
        +min_percent: int
        +select(matches) list
    }
    class BestMatchStrategy { +select(matches) list }
    class RecommendationService {
        <<context>>
        -strategy: MatchStrategy
        +set_strategy(strategy)
        +recommend(raw_ingredients, limit) RecommendationResult
        +analyze(recipe, available_ids, assume_staples)$ RecipeMatch
    }
    class RecipeMatch {
        +recipe: Recipe
        +matched: tuple
        +missing: tuple
        +match_percent: int
        +is_complete: bool
    }
    MatchStrategy <|.. ExactMatchStrategy
    MatchStrategy <|.. PartialMatchStrategy
    MatchStrategy <|.. BestMatchStrategy
    RecommendationService o-- MatchStrategy : uses
    RecommendationService ..> RecipeMatch : creates
    MatchStrategy ..> RecipeMatch : filters and sorts
```
