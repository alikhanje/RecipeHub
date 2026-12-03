"""Shared pytest fixtures for the whole test suite."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import translation

from apps.core.config import ConfigurationService
from apps.ingredients.models import Ingredient
from apps.recipes.models import Category, Recipe, RecipeIngredient


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """Use a fast password hasher in tests; the real one is slow by design."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def isolated_cache_and_config():
    """Each test starts with an empty cache and freshly loaded configuration.

    The reload happens at *setup*: by then pytest-django has restored any
    settings overridden by the previous test (a teardown reload could run
    before that restore and keep stale overrides).
    """
    cache.clear()
    ConfigurationService().reload()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def english_by_default():
    """Every test starts in English, even if a previous request switched to Russian."""
    translation.activate("en")
    yield
    translation.activate("en")


@pytest.fixture
def recipehub_settings(settings):
    """Override RECIPEHUB values: ``recipehub_settings(popular_recipes_limit=2)``."""

    def _apply(**overrides):
        settings.RECIPEHUB = overrides
        return ConfigurationService().reload()

    return _apply


@pytest.fixture
def all_categories(db):
    """The six catalog categories, keyed by slug."""
    rows = [
        ("main-courses", "Main Courses"), ("soups", "Soups"), ("salads", "Salads"),
        ("appetizers", "Appetizers"), ("desserts", "Desserts"), ("breakfast", "Breakfast"),
    ]
    return {
        slug: Category.objects.get_or_create(slug=slug, defaults={"name": name, "display_order": i})[0]
        for i, (slug, name) in enumerate(rows, start=1)
    }


@pytest.fixture
def make_user(db):
    """Factory fixture: ``make_user("alice")`` creates a user with a unique e-mail."""

    def _make(username: str = "alice", password: str = "S3cure-pass!"):
        return get_user_model().objects.create_user(
            username=username, email=f"{username}@example.com", password=password
        )

    return _make


@pytest.fixture
def user(make_user):
    return make_user("alice")


@pytest.fixture
def category(db):
    """The "Soups" category (reused if ``all_categories`` already created it)."""
    return Category.objects.get_or_create(slug="soups", defaults={"name": "Soups", "display_order": 2})[0]


@pytest.fixture
def make_recipe(db, category):
    """Factory fixture that builds a recipe with ingredients in one call.

    ``ingredients`` accepts names (required ingredients) or
    ``(name, {"is_optional": True, ...})`` tuples.
    """

    def _make(title: str = "Tomato Soup", ingredients=(), recipe_category=None, **fields):
        fields.setdefault("description", f"A recipe for {title}.")
        fields.setdefault("prep_time_minutes", 10)
        fields.setdefault("cook_time_minutes", 20)
        recipe = Recipe.objects.create(
            title=title, category=recipe_category or category, **fields
        )
        for position, entry in enumerate(ingredients, start=1):
            name, extra = (entry, {}) if isinstance(entry, str) else entry
            ingredient, _ = Ingredient.objects.get_or_create(name=Ingredient.normalize_name(name))
            RecipeIngredient.objects.create(
                recipe=recipe, ingredient=ingredient, position=position, **extra
            )
        return recipe

    return _make
