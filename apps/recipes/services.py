"""Business logic for recipes.

Services sit between views/commands and repositories. They contain the
application rules and use the design patterns; they never render HTML.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from django.core.cache import cache
from django.core.paginator import Page, Paginator

from apps.core.config import get_config

from .adapters import RecipeSource
from .factories import RecipeFactoryProvider, RecipeValidationError, UnknownCategoryError
from .models import Category, Recipe
from .repositories import CategoryRepository, RecipeRepository


@dataclass
class ImportReport:
    """Outcome of one import run."""

    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # already in the database
    errors: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return (
            f"{len(self.created)} created, {len(self.skipped)} skipped (already exist), "
            f"{len(self.errors)} error(s)"
        )


class RecipeImportService:
    """Imports recipes from any :class:`RecipeSource` (Adapter pattern client).

    For each recipe the matching category factory is chosen
    (Factory Method pattern client), so category rules are applied
    consistently no matter where the data came from.
    """

    def __init__(
        self,
        recipe_repository: RecipeRepository | None = None,
        factory_provider: type[RecipeFactoryProvider] = RecipeFactoryProvider,
    ) -> None:
        self.recipes = recipe_repository or RecipeRepository()
        self.factory_provider = factory_provider

    def import_from(self, source: RecipeSource) -> ImportReport:
        report = ImportReport()
        recipe_data = source.get_recipes()
        report.errors.extend(source.errors)

        for data in recipe_data:
            if self.recipes.exists_with_title(data.title):
                report.skipped.append(data.title)
                continue
            try:
                factory = self.factory_provider.get_factory(data.category_slug)
                recipe = factory.create(data)
            except (RecipeValidationError, UnknownCategoryError) as exc:
                report.errors.append(f"{data.title}: {exc}")
            else:
                report.created.append(recipe.title)
        return report


@dataclass(frozen=True)
class CatalogFilters:
    """Validated catalog filter values (``None`` = no filter)."""

    category: str | None = None
    max_time: int | None = None
    min_rating: Decimal | None = None
    sort: str = "popular"

    @property
    def is_active(self) -> bool:
        return any(v is not None for v in (self.category, self.max_time, self.min_rating))


class RecipeQueryService:
    """Read-side recipe operations used by the website."""

    POPULAR_CACHE_KEY = "recipes:popular"

    def __init__(
        self,
        recipe_repository: RecipeRepository | None = None,
        category_repository: CategoryRepository | None = None,
    ) -> None:
        self.recipes = recipe_repository or RecipeRepository()
        self.categories = category_repository or CategoryRepository()

    def list_categories(self) -> list[Category]:
        """All categories with ``recipe_count``, in display order."""
        return list(self.categories.list_with_recipe_counts())

    def list_categories_with_covers(self) -> list[Category]:
        """Categories with ``recipe_count`` and a cover photo (home page tiles)."""
        return list(self.categories.list_with_covers())

    def get_catalog_page(self, filters: CatalogFilters, page_number=None) -> Page:
        """One page of the filtered catalog (invalid page numbers fall back safely)."""
        queryset = self.recipes.filter_catalog(
            category_slug=filters.category,
            max_total_time=filters.max_time,
            min_rating=filters.min_rating,
            sort=filters.sort,
        )
        return self._paginate(queryset, page_number)

    def search(self, query: str, page_number=None) -> Page:
        """Recipes whose name contains ``query``."""
        return self._paginate(self.recipes.search_by_title(query), page_number)

    def get_recipe_detail(self, slug: str) -> Recipe | None:
        return self.recipes.get_detail(slug)

    def get_related_recipes(self, recipe: Recipe, limit: int = 4) -> list[Recipe]:
        return list(self.recipes.list_related(recipe, limit))

    @staticmethod
    def _paginate(queryset, page_number) -> Page:
        paginator = Paginator(queryset, get_config().catalog_page_size)
        return paginator.get_page(page_number)  # handles "abc", 0, 999 ...

    def get_popular_recipes(self) -> list[Recipe]:
        """Top-rated recipes, cached because the home page shows them on every visit.

        The cache is cleared by ``PopularRecipesCacheObserver`` whenever a
        rating changes, so users always see up-to-date rankings.
        """
        config = get_config()
        return cache.get_or_set(
            self.POPULAR_CACHE_KEY,
            lambda: list(self.recipes.list_popular(config.popular_recipes_limit)),
            timeout=config.popular_cache_seconds,
        )

    @classmethod
    def invalidate_popular_cache(cls) -> None:
        cache.delete(cls.POPULAR_CACHE_KEY)
