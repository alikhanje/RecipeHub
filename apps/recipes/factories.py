"""Factory Method pattern (creational) - creating recipes by category.

Problem
    Recipes of different categories follow different rules: a soup or a main
    course must have a cooking time, a salad does not; a dessert usually
    serves 8, a breakfast 2. Code that creates recipes (imports, seeding,
    future admin tools) should not be full of ``if category == ...`` checks.

Solution
    ``RecipeFactory`` (the *Creator*) defines the full creation algorithm in
    :meth:`RecipeFactory.create`, but delegates the step "construct the
    Recipe object" to the *factory method* :meth:`RecipeFactory.create_recipe`.
    Each *Concrete Creator* (``MainCourseFactory``, ``DessertFactory``, ...)
    overrides that method and so decides how its category's recipe is built.
    :class:`RecipeFactoryProvider` picks the right factory for a category.

Participants
    Creator           RecipeFactory
    Concrete creators MainCourseFactory, SoupFactory, SaladFactory,
                      AppetizerFactory, DessertFactory, BreakfastFactory
    Product           apps.recipes.models.Recipe
    Client            RecipeImportService (apps/recipes/services.py)

Usage::

    factory = RecipeFactoryProvider.get_factory("desserts")
    recipe = factory.create(recipe_data)   # validated, saved, with ingredients and steps
"""

from abc import ABC, abstractmethod
from typing import ClassVar

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction

from apps.ingredients.models import Ingredient
from apps.ingredients.repositories import IngredientRepository

from .dto import RecipeData
from .models import Category, Recipe, RecipeIngredient
from .repositories import CategoryRepository, RecipeRepository
from .video import normalize_youtube_url, youtube_video_id


# Only web URLs are accepted for images (rejects e.g. "javascript:" links).
_IMAGE_URL_VALIDATOR = URLValidator(schemes=["http", "https"])

#: Plausibility limits for nutrition values per serving.
MAX_CALORIES = 5000
MAX_MACRO_GRAMS = 1000


class RecipeValidationError(ValueError):
    """The recipe data breaks a rule of its category."""


class UnknownCategoryError(LookupError):
    """No factory (or no Category row) exists for the given category slug."""


class RecipeFactory(ABC):
    """Creator: builds, validates and saves a recipe of one category."""

    #: Slug of the Category this factory produces recipes for.
    category_slug: ClassVar[str]
    #: Whether recipes of this category must have a cooking time > 0.
    requires_cooking: ClassVar[bool] = False

    def __init__(
        self,
        recipe_repository: RecipeRepository | None = None,
        ingredient_repository: IngredientRepository | None = None,
        category_repository: CategoryRepository | None = None,
    ) -> None:
        self.recipes = recipe_repository or RecipeRepository()
        self.ingredients = ingredient_repository or IngredientRepository()
        self.categories = category_repository or CategoryRepository()

    # -- the factory method ------------------------------------------------

    @abstractmethod
    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        """Construct (but do not save) the Recipe object for this category."""

    # -- the operation that uses the factory method ------------------------

    def create(self, data: RecipeData) -> Recipe:
        """Validate ``data`` and save a complete recipe in one transaction."""
        self.validate(data)
        category = self.categories.get_by_slug(self.category_slug)
        if category is None:
            raise UnknownCategoryError(f"Category {self.category_slug!r} does not exist")

        with transaction.atomic():
            recipe = self.create_recipe(data, category)
            recipe.save()
            for position, line in enumerate(data.ingredients, start=1):
                ingredient, _ = self.ingredients.get_or_create(line.name)
                self.recipes.add_ingredient(
                    recipe,
                    ingredient,
                    position=position,
                    quantity=line.quantity,
                    unit=line.unit,
                    note=line.note,
                    is_optional=line.is_optional,
                )
            self.recipes.add_steps(recipe, data.steps)
        return recipe

    def validate(self, data: RecipeData) -> None:
        """Rules shared by all categories, plus ``requires_cooking``."""
        if data.category_slug != self.category_slug:
            raise RecipeValidationError(
                f"{type(self).__name__} cannot create a {data.category_slug!r} recipe"
            )
        if not data.title.strip():
            raise RecipeValidationError("A recipe needs a title.")
        if not data.description.strip():
            raise RecipeValidationError(f"{data.title}: a description is required.")
        if data.prep_time_minutes < 0 or data.cook_time_minutes < 0:
            raise RecipeValidationError(f"{data.title}: times cannot be negative.")
        if data.prep_time_minutes + data.cook_time_minutes <= 0:
            raise RecipeValidationError(f"{data.title}: total time must be greater than zero.")
        if self.requires_cooking and data.cook_time_minutes <= 0:
            raise RecipeValidationError(
                f"{data.title}: {self.category_slug} recipes need a cooking time."
            )
        if data.servings is not None and data.servings < 1:
            raise RecipeValidationError(f"{data.title}: servings must be at least 1.")
        if data.difficulty is not None and data.difficulty not in Recipe.Difficulty.values:
            raise RecipeValidationError(f"{data.title}: unknown difficulty {data.difficulty!r}.")
        if data.image_url:
            try:
                _IMAGE_URL_VALIDATOR(data.image_url)
            except ValidationError as exc:
                raise RecipeValidationError(f"{data.title}: image URL must be an http(s) URL.") from exc
        if data.video_url and youtube_video_id(data.video_url) is None:
            raise RecipeValidationError(f"{data.title}: video link must be a YouTube video URL.")
        if data.calories is not None and not 0 <= data.calories <= MAX_CALORIES:
            raise RecipeValidationError(f"{data.title}: calories must be between 0 and {MAX_CALORIES}.")
        for label, grams in (("protein", data.protein_grams), ("fat", data.fat_grams),
                             ("carbs", data.carbs_grams)):
            if grams is not None and not 0 <= grams <= MAX_MACRO_GRAMS:
                raise RecipeValidationError(
                    f"{data.title}: {label} must be between 0 and {MAX_MACRO_GRAMS} g."
                )
        if not data.ingredients:
            raise RecipeValidationError(f"{data.title}: at least one ingredient is required.")
        if not data.steps:
            raise RecipeValidationError(f"{data.title}: at least one step is required.")

        valid_units = set(RecipeIngredient.Unit.values)
        seen: set[str] = set()
        for line in data.ingredients:
            name = Ingredient.normalize_name(line.name)
            if not name:
                raise RecipeValidationError(f"{data.title}: ingredient name is empty.")
            if name in seen:
                raise RecipeValidationError(f"{data.title}: {name!r} is listed twice.")
            seen.add(name)
            if line.quantity is not None and line.quantity <= 0:
                raise RecipeValidationError(f"{data.title}: quantity of {name!r} must be positive.")
            if line.unit not in valid_units:
                raise RecipeValidationError(f"{data.title}: unknown unit {line.unit!r}.")

    # -- helper for concrete creators ---------------------------------------

    @staticmethod
    def _new_recipe(
        data: RecipeData,
        category: Category,
        default_servings: int,
        default_difficulty: str,
    ) -> Recipe:
        return Recipe(
            title=data.title.strip(),
            description=data.description.strip(),
            category=category,
            prep_time_minutes=data.prep_time_minutes,
            cook_time_minutes=data.cook_time_minutes,
            servings=data.servings or default_servings,
            difficulty=data.difficulty or default_difficulty,
            image_url=data.image_url,
            video_url=normalize_youtube_url(data.video_url),
            calories=data.calories,
            protein_grams=data.protein_grams,
            fat_grams=data.fat_grams,
            carbs_grams=data.carbs_grams,
        )


# --- Concrete creators -------------------------------------------------------


class MainCourseFactory(RecipeFactory):
    category_slug = "main-courses"
    requires_cooking = True

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=4,
                                default_difficulty=Recipe.Difficulty.MEDIUM)


class SoupFactory(RecipeFactory):
    category_slug = "soups"
    requires_cooking = True

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=6,
                                default_difficulty=Recipe.Difficulty.EASY)


class SaladFactory(RecipeFactory):
    category_slug = "salads"  # no cooking required

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=2,
                                default_difficulty=Recipe.Difficulty.EASY)


class AppetizerFactory(RecipeFactory):
    category_slug = "appetizers"

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=4,
                                default_difficulty=Recipe.Difficulty.EASY)


class DessertFactory(RecipeFactory):
    category_slug = "desserts"

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=8,
                                default_difficulty=Recipe.Difficulty.MEDIUM)


class BreakfastFactory(RecipeFactory):
    category_slug = "breakfast"

    def create_recipe(self, data: RecipeData, category: Category) -> Recipe:
        return self._new_recipe(data, category, default_servings=2,
                                default_difficulty=Recipe.Difficulty.EASY)


class RecipeFactoryProvider:
    """Returns the concrete factory responsible for a category slug.

    Supporting a new category means writing one new factory class and adding
    it to ``_factories`` - no client code changes.
    """

    _factories: ClassVar[dict[str, type[RecipeFactory]]] = {
        factory.category_slug: factory
        for factory in (
            MainCourseFactory, SoupFactory, SaladFactory,
            AppetizerFactory, DessertFactory, BreakfastFactory,
        )
    }

    @classmethod
    def get_factory(cls, category_slug: str, **dependencies) -> RecipeFactory:
        try:
            factory_class = cls._factories[category_slug]
        except KeyError as exc:
            raise UnknownCategoryError(f"No recipe factory for category {category_slug!r}") from exc
        return factory_class(**dependencies)

    @classmethod
    def supported_categories(cls) -> list[str]:
        return list(cls._factories)
