"""Factory Method pattern: category factories create complete recipes."""

from decimal import Decimal

import pytest

from apps.recipes.dto import IngredientLine, RecipeData
from apps.recipes.factories import (
    AppetizerFactory,
    BreakfastFactory,
    DessertFactory,
    MainCourseFactory,
    RecipeFactory,
    RecipeFactoryProvider,
    RecipeValidationError,
    SaladFactory,
    SoupFactory,
    UnknownCategoryError,
)
from apps.recipes.models import Recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def make_data(category_slug="desserts", **overrides):
    values = {
        "title": "Test Recipe",
        "category_slug": category_slug,
        "description": "Tasty.",
        "prep_time_minutes": 10,
        "cook_time_minutes": 20,
        "ingredients": (
            IngredientLine("Flour", Decimal("200"), "g"),
            IngredientLine("salt"),
            IngredientLine("berries", Decimal("50"), "g", "fresh", is_optional=True),
        ),
        "steps": ("Mix.", "Bake."),
    }
    values.update(overrides)
    return RecipeData(**values)


@pytest.mark.parametrize(
    ("slug", "factory_class"),
    [
        ("main-courses", MainCourseFactory), ("soups", SoupFactory), ("salads", SaladFactory),
        ("appetizers", AppetizerFactory), ("desserts", DessertFactory), ("breakfast", BreakfastFactory),
    ],
)
def test_provider_returns_the_right_factory(slug, factory_class):
    factory = RecipeFactoryProvider.get_factory(slug)
    assert type(factory) is factory_class
    assert isinstance(factory, RecipeFactory)


def test_provider_rejects_unknown_category():
    with pytest.raises(UnknownCategoryError):
        RecipeFactoryProvider.get_factory("drinks")


def test_factory_creates_complete_recipe(all_categories):
    recipe = DessertFactory().create(make_data())

    recipe = Recipe.objects.get(pk=recipe.pk)
    assert recipe.category == all_categories["desserts"]
    assert recipe.slug == "test-recipe"
    lines = list(recipe.recipe_ingredients.select_related("ingredient"))
    assert [(l.ingredient.name, l.quantity_display, l.is_optional) for l in lines] == [
        ("flour", "200 g", False),
        ("salt", "to taste", False),
        ("berries", "50 g", True),
    ]
    assert lines[2].note == "fresh"
    assert [s.instruction for s in recipe.steps.all()] == ["Mix.", "Bake."]


@pytest.mark.parametrize(
    ("slug", "servings", "difficulty"),
    [
        ("main-courses", 4, "medium"), ("soups", 6, "easy"), ("salads", 2, "easy"),
        ("appetizers", 4, "easy"), ("desserts", 8, "medium"), ("breakfast", 2, "easy"),
    ],
)
def test_each_factory_applies_its_category_defaults(all_categories, slug, servings, difficulty):
    recipe = RecipeFactoryProvider.get_factory(slug).create(make_data(slug))
    assert (recipe.servings, recipe.difficulty) == (servings, difficulty)


def test_explicit_values_override_factory_defaults(all_categories):
    recipe = DessertFactory().create(make_data(servings=3, difficulty="hard"))
    assert (recipe.servings, recipe.difficulty) == (3, "hard")


@pytest.mark.parametrize("slug", ["soups", "main-courses"])
def test_cooked_categories_require_cooking_time(all_categories, slug):
    with pytest.raises(RecipeValidationError, match="cooking time"):
        RecipeFactoryProvider.get_factory(slug).create(make_data(slug, cook_time_minutes=0))


def test_salad_may_have_no_cooking_time(all_categories):
    recipe = SaladFactory().create(make_data("salads", cook_time_minutes=0))
    assert recipe.cook_time_minutes == 0


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"title": "  "}, "title"),
        ({"description": ""}, "description"),
        ({"prep_time_minutes": 0, "cook_time_minutes": 0}, "total time"),
        ({"ingredients": ()}, "ingredient"),
        ({"steps": ()}, "step"),
        ({"servings": 0}, "servings"),
        ({"difficulty": "extreme"}, "difficulty"),
        ({"ingredients": (IngredientLine("salt"), IngredientLine(" SALT "))}, "twice"),
        ({"ingredients": (IngredientLine("flour", Decimal("0"), "g"),)}, "positive"),
        ({"ingredients": (IngredientLine("flour", Decimal("1"), "bucket"),)}, "unit"),
    ],
)
def test_invalid_data_is_rejected(all_categories, overrides, message):
    with pytest.raises(RecipeValidationError, match=message):
        DessertFactory().create(make_data(**overrides))
    assert not Recipe.objects.exists()


def test_factory_refuses_data_of_another_category(all_categories):
    with pytest.raises(RecipeValidationError):
        DessertFactory().create(make_data("soups"))


def test_missing_category_row_is_reported(db):
    with pytest.raises(UnknownCategoryError):
        DessertFactory().create(make_data())
