"""Unit tests for small pieces of model logic."""

from decimal import Decimal

import pytest

from apps.ingredients.models import Ingredient
from apps.recipes.models import Recipe, RecipeIngredient

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Tomato", "tomato"),
        ("  Black   Pepper ", "black pepper"),
        ("OLIVE\toil", "olive oil"),
    ],
)
def test_ingredient_name_is_normalized(raw, expected):
    assert Ingredient.normalize_name(raw) == expected


@pytest.mark.parametrize(
    ("quantity", "unit", "expected"),
    [
        (Decimal("2.00"), "pcs", "2 pcs"),
        (Decimal("0.50"), "", "0.5"),
        (Decimal("1.25"), "l", "1.25 l"),
        (Decimal("300"), "g", "300 g"),
        (None, "", "to taste"),
    ],
)
def test_quantity_display(quantity, unit, expected):
    line = RecipeIngredient(quantity=quantity, unit=unit)
    assert line.quantity_display == expected


def test_total_time_is_prep_plus_cook():
    recipe = Recipe(prep_time_minutes=15, cook_time_minutes=40)
    assert recipe.total_time_minutes == 55


@pytest.mark.django_db
def test_ingredient_save_stores_normalized_name():
    ingredient = Ingredient.objects.create(name="  Red  ONION ")
    ingredient.refresh_from_db()
    assert ingredient.name == "red onion"


@pytest.mark.django_db
def test_recipe_slug_is_generated_and_unique(make_recipe):
    first = make_recipe("Tomato Soup")
    second = make_recipe("Tomato Soup")

    assert first.slug == "tomato-soup"
    assert second.slug == "tomato-soup-2"


@pytest.mark.django_db
def test_resaving_recipe_keeps_its_slug(make_recipe):
    recipe = make_recipe("Tomato Soup")
    recipe.title = "Roasted Tomato Soup"
    recipe.save()
    assert recipe.slug == "tomato-soup"
