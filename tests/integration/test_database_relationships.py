"""Integration tests for relationships and database-level constraints."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.ingredients.models import Ingredient
from apps.recipes.models import Category, Recipe, RecipeIngredient, RecipeStep
from apps.reviews.models import Review
from apps.users.models import Favorite

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def assert_integrity_error(create):
    """Run ``create`` in a savepoint and expect the database to reject it."""
    with pytest.raises(IntegrityError), transaction.atomic():
        create()


# --- One-to-many -----------------------------------------------------------

def test_category_has_many_recipes(category, make_recipe):
    make_recipe("Tomato Soup")
    make_recipe("Borscht")
    assert set(category.recipes.values_list("title", flat=True)) == {"Tomato Soup", "Borscht"}


def test_category_with_recipes_cannot_be_deleted(category, make_recipe):
    make_recipe()
    with pytest.raises(ProtectedError):
        category.delete()


def test_recipe_steps_are_ordered_and_unique(make_recipe):
    recipe = make_recipe()
    RecipeStep.objects.create(recipe=recipe, order=2, instruction="Simmer.")
    RecipeStep.objects.create(recipe=recipe, order=1, instruction="Chop.")

    assert [s.order for s in recipe.steps.all()] == [1, 2]
    assert_integrity_error(lambda: RecipeStep.objects.create(recipe=recipe, order=1, instruction="Dup"))


# --- Many-to-many ----------------------------------------------------------

def test_recipe_ingredients_many_to_many(make_recipe):
    soup = make_recipe("Tomato Soup", ingredients=["tomato", "onion"])
    salad = make_recipe("Tomato Salad", ingredients=["tomato", "cucumber"])

    tomato = Ingredient.objects.get(name="tomato")
    assert set(soup.ingredients.values_list("name", flat=True)) == {"tomato", "onion"}
    assert set(tomato.recipes.all()) == {soup, salad}


def test_same_ingredient_cannot_appear_twice_in_recipe(make_recipe):
    recipe = make_recipe(ingredients=["tomato"])
    tomato = Ingredient.objects.get(name="tomato")
    assert_integrity_error(
        lambda: RecipeIngredient.objects.create(recipe=recipe, ingredient=tomato)
    )


def test_ingredient_used_by_recipe_is_protected(make_recipe):
    make_recipe(ingredients=["tomato"])
    with pytest.raises(ProtectedError):
        Ingredient.objects.get(name="tomato").delete()


def test_deleting_recipe_cascades_to_dependents(make_recipe, user):
    recipe = make_recipe(ingredients=["tomato"])
    RecipeStep.objects.create(recipe=recipe, order=1, instruction="Cook.")
    Review.objects.create(user=user, recipe=recipe, rating=5)
    Favorite.objects.create(user=user, recipe=recipe)

    recipe.delete()

    assert not RecipeIngredient.objects.exists()
    assert not RecipeStep.objects.exists()
    assert not Review.objects.exists()
    assert not Favorite.objects.exists()
    assert Ingredient.objects.filter(name="tomato").exists()  # dictionary is kept


def test_user_favorite_recipes_many_to_many(make_recipe, user):
    soup = make_recipe("Soup")
    salad = make_recipe("Salad")
    Favorite.objects.create(user=user, recipe=soup)
    Favorite.objects.create(user=user, recipe=salad)

    assert set(user.favorite_recipes.all()) == {soup, salad}
    assert list(soup.favorited_by.all()) == [user]


# --- Constraints -----------------------------------------------------------

def test_one_review_per_user_per_recipe(make_recipe, user):
    recipe = make_recipe()
    Review.objects.create(user=user, recipe=recipe, rating=4)
    assert_integrity_error(lambda: Review.objects.create(user=user, recipe=recipe, rating=5))


@pytest.mark.parametrize("rating", [0, 6])
def test_review_rating_must_be_between_1_and_5(make_recipe, user, rating):
    recipe = make_recipe()
    assert_integrity_error(lambda: Review.objects.create(user=user, recipe=recipe, rating=rating))


def test_favorite_is_unique_per_user(make_recipe, user):
    recipe = make_recipe()
    Favorite.objects.create(user=user, recipe=recipe)
    assert_integrity_error(lambda: Favorite.objects.create(user=user, recipe=recipe))


def test_recipe_needs_positive_total_time(category):
    assert_integrity_error(
        lambda: Recipe.objects.create(
            title="Nothing", description="-", category=category,
            prep_time_minutes=0, cook_time_minutes=0,
        )
    )


def test_recipe_average_rating_cannot_exceed_5(make_recipe):
    recipe = make_recipe()
    recipe.average_rating = Decimal("5.5")
    assert_integrity_error(recipe.save)


def test_ingredient_quantity_must_be_positive_or_null(make_recipe):
    recipe = make_recipe()
    salt = Ingredient.objects.create(name="salt")
    RecipeIngredient.objects.create(recipe=recipe, ingredient=salt, quantity=None)  # "to taste"

    pepper = Ingredient.objects.create(name="pepper")
    assert_integrity_error(
        lambda: RecipeIngredient.objects.create(recipe=recipe, ingredient=pepper, quantity=Decimal("0"))
    )


def test_ingredient_names_are_unique_after_normalization(db):
    Ingredient.objects.create(name="Tomato")
    assert_integrity_error(lambda: Ingredient.objects.create(name=" TOMATO "))


def test_category_slug_is_unique(category):
    assert_integrity_error(lambda: Category.objects.create(name="Other", slug="soups"))
