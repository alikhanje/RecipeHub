"""Data access for recipes and categories."""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.db.models import Avg, Count, F, OuterRef, Prefetch, Subquery

from apps.core.repositories import BaseRepository

from .models import Category, Recipe, RecipeIngredient, RecipeStep


class CategoryRepository(BaseRepository):
    model = Category

    def get_by_slug(self, slug: str) -> Category | None:
        return self.get_queryset().filter(slug=slug).first()

    def list_with_recipe_counts(self) -> models.QuerySet:
        """All categories, each annotated with ``recipe_count``.

        Django ignores ``Meta.ordering`` in aggregate (GROUP BY) queries, so
        the display order is applied explicitly.
        """
        return (
            self.get_queryset()
            .annotate(recipe_count=Count("recipes"))
            .order_by(*Category._meta.ordering)
        )

    def list_with_covers(self) -> models.QuerySet:
        """Categories with ``recipe_count`` and ``cover_url``.

        ``cover_url`` is the photo of the category's most popular recipe,
        computed in the same SQL query with a subquery.
        """
        top_photo = (
            Recipe.objects.filter(category=OuterRef("pk"))
            .exclude(image_url="")
            .order_by("-average_rating", "-rating_count", "title")
            .values("image_url")[:1]
        )
        return self.list_with_recipe_counts().annotate(cover_url=Subquery(top_photo))


class RecipeRepository(BaseRepository):
    model = Recipe

    #: Sort options accepted by :meth:`filter_catalog`.
    SORT_OPTIONS = {
        "popular": ("-average_rating", "-rating_count", "title"),
        "newest": ("-created_at", "title"),
        "quickest": ("total_time", "title"),
        "title": ("title",),
    }

    def get_queryset(self) -> models.QuerySet:
        # Every recipe card shows its category, so join it by default.
        return super().get_queryset().select_related("category")

    @staticmethod
    def _with_total_time(queryset: models.QuerySet) -> models.QuerySet:
        """Annotate ``total_time`` (prep + cook) so it can be filtered/sorted in SQL."""
        return queryset.annotate(total_time=F("prep_time_minutes") + F("cook_time_minutes"))

    def get_by_slug(self, slug: str) -> Recipe | None:
        return self.get_queryset().filter(slug=slug).first()

    def exists_with_title(self, title: str) -> bool:
        """Case-insensitive duplicate check used by imports."""
        return self.get_queryset().filter(title__iexact=title.strip()).exists()

    def fill_missing_fields(self, title: str, **values) -> bool:
        """Copy ``values`` onto the recipe with this title, but only into empty fields.

        Existing values (e.g. set by an admin) are never overwritten.
        Returns True if anything changed.
        """
        recipe = self.model.objects.filter(title__iexact=title.strip()).first()
        if recipe is None:
            return False
        changed = [
            name for name, value in values.items()
            if value not in (None, "") and getattr(recipe, name) in (None, "")
        ]
        for name in changed:
            setattr(recipe, name, values[name])
        if changed:
            recipe.save(update_fields=[*changed, "updated_at"])
        return bool(changed)

    def add_ingredient(self, recipe: Recipe, ingredient, position: int, **fields) -> RecipeIngredient:
        """Link an ingredient to a recipe (quantity, unit, note, is_optional)."""
        return RecipeIngredient.objects.create(
            recipe=recipe, ingredient=ingredient, position=position, **fields
        )

    def add_steps(self, recipe: Recipe, instructions: Iterable[str]) -> None:
        """Create numbered steps (1, 2, 3, ...) in one query."""
        RecipeStep.objects.bulk_create(
            RecipeStep(recipe=recipe, order=number, instruction=text)
            for number, text in enumerate(instructions, start=1)
        )

    def get_detail(self, slug: str) -> Recipe | None:
        """A recipe with everything its detail page needs, in a fixed number of queries."""
        return (
            self.get_queryset()
            .prefetch_related(
                Prefetch(
                    "recipe_ingredients",
                    queryset=RecipeIngredient.objects.select_related("ingredient"),
                ),
                "steps",
                "reviews__user",
            )
            .filter(slug=slug)
            .first()
        )

    def list_popular(self, limit: int = 8) -> models.QuerySet:
        """Highest-rated recipes that have at least one rating."""
        return (
            self.get_queryset()
            .filter(rating_count__gt=0)
            .order_by(*self.SORT_OPTIONS["popular"])[:limit]
        )

    def list_by_author(self, user) -> models.QuerySet:
        """Recipes shared by ``user``, newest first."""
        return self.get_queryset().filter(author=user).order_by("-created_at", "title")

    def list_related(self, recipe: Recipe, limit: int = 4) -> models.QuerySet:
        """Other recipes of the same category, most popular first."""
        return (
            self.get_queryset()
            .filter(category_id=recipe.category_id)
            .exclude(pk=recipe.pk)
            .order_by(*self.SORT_OPTIONS["popular"])[:limit]
        )

    def search_by_title(self, query: str) -> models.QuerySet:
        """Case-insensitive title search. The ORM escapes ``query`` safely."""
        query = " ".join(query.split())
        if not query:
            return self.get_queryset().none()
        return self.get_queryset().filter(title__icontains=query).order_by(
            *self.SORT_OPTIONS["popular"]
        )

    def filter_catalog(
        self,
        category_slug: str | None = None,
        max_total_time: int | None = None,
        min_rating: float | None = None,
        sort: str = "popular",
    ) -> models.QuerySet:
        """Catalog listing filtered by category, total cooking time and rating."""
        queryset = self._with_total_time(self.get_queryset())
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        if max_total_time is not None:
            queryset = queryset.filter(total_time__lte=max_total_time)
        if min_rating is not None:
            queryset = queryset.filter(average_rating__gte=min_rating)
        ordering = self.SORT_OPTIONS.get(sort, self.SORT_OPTIONS["popular"])
        return queryset.order_by(*ordering)

    def find_candidates_by_ingredients(self, ingredient_ids: Iterable[int]) -> list[Recipe]:
        """Recipes that use at least one of the given ingredients.

        Each recipe comes with its ingredient links prefetched, so the
        recommendation strategies can compare ingredient sets without extra
        queries per recipe.
        """
        ids = list(ingredient_ids)
        if not ids:
            return []
        queryset = (
            self.get_queryset()
            .filter(recipe_ingredients__ingredient_id__in=ids)
            .distinct()
            .prefetch_related(
                Prefetch(
                    "recipe_ingredients",
                    queryset=RecipeIngredient.objects.select_related("ingredient"),
                )
            )
        )
        return list(queryset)

    def update_rating_stats(self, recipe: Recipe) -> Recipe:
        """Recalculate ``average_rating`` / ``rating_count`` from the reviews table."""
        stats = recipe.reviews.aggregate(average=Avg("rating"), count=Count("id"))
        average = stats["average"] or 0
        recipe.average_rating = Decimal(str(average)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        recipe.rating_count = stats["count"]
        recipe.save(update_fields=["average_rating", "rating_count", "updated_at"])
        return recipe
