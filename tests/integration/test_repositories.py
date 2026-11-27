"""Integration tests for the Data Access Layer (repositories)."""

from decimal import Decimal

import pytest

from apps.ingredients.models import Ingredient
from apps.ingredients.repositories import IngredientRepository
from apps.recipes.models import Category
from apps.recipes.repositories import CategoryRepository, RecipeRepository
from apps.reviews.models import Review
from apps.reviews.repositories import ReviewRepository
from apps.users.repositories import FavoriteRepository

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


# --- BaseRepository (exercised through a concrete subclass) ---------------

def test_base_crud_operations():
    repo = IngredientRepository()

    created = repo.create(name="Garlic")
    assert repo.get_by_id(created.pk) == created
    assert repo.count() == 1

    repo.update(created, is_staple=True)
    assert repo.get_by_id(created.pk).is_staple is True

    repo.delete(created)
    assert repo.get_by_id(created.pk) is None


# --- IngredientRepository --------------------------------------------------

def test_ingredient_get_or_create_is_case_insensitive():
    repo = IngredientRepository()
    first, created_first = repo.get_or_create("Tomato")
    second, created_second = repo.get_or_create("  tomato ")

    assert created_first and not created_second
    assert first == second


def test_ingredient_find_by_names_ignores_unknown_and_blank():
    repo = IngredientRepository()
    for name in ("tomato", "onion", "garlic"):
        repo.create(name=name)

    found = repo.find_by_names(["Tomato", "GARLIC", "unicorn", "  "])
    assert set(found.values_list("name", flat=True)) == {"tomato", "garlic"}


def test_ingredient_search_by_prefix():
    repo = IngredientRepository()
    for name in ("tomato", "tomato paste", "onion"):
        repo.create(name=name)

    assert list(repo.search_by_prefix("Tom").values_list("name", flat=True)) == ["tomato", "tomato paste"]
    assert list(repo.search_by_prefix("   ")) == []


def test_list_staples():
    repo = IngredientRepository()
    repo.create(name="salt", is_staple=True)
    repo.create(name="tomato")
    assert list(repo.list_staples().values_list("name", flat=True)) == ["salt"]


# --- CategoryRepository ----------------------------------------------------

def test_categories_with_counts_keep_display_order(category, make_recipe):
    desserts = Category.objects.create(name="Desserts", slug="desserts", display_order=1)
    make_recipe("Cake", recipe_category=desserts)
    make_recipe("Pie", recipe_category=desserts)

    result = [(c.slug, c.recipe_count) for c in CategoryRepository().list_with_recipe_counts()]
    assert result == [("desserts", 2), ("soups", 0)]


# --- RecipeRepository ------------------------------------------------------

def test_list_popular_orders_by_rating_and_skips_unrated(make_recipe):
    make_recipe("Good", average_rating=Decimal("4.20"), rating_count=5)
    make_recipe("Best", average_rating=Decimal("4.90"), rating_count=3)
    make_recipe("Unrated")

    titles = [r.title for r in RecipeRepository().list_popular()]
    assert titles == ["Best", "Good"]


def test_search_by_title_is_case_insensitive_and_safe(make_recipe):
    make_recipe("Tomato Soup")
    make_recipe("Greek Salad")
    repo = RecipeRepository()

    assert [r.title for r in repo.search_by_title("  tomato ")] == ["Tomato Soup"]
    assert list(repo.search_by_title("")) == []
    # SQL metacharacters are treated as plain text, not as SQL.
    assert list(repo.search_by_title("'; DROP TABLE recipes_recipe; --")) == []
    assert repo.count() == 2


def test_filter_catalog_by_category_time_and_rating(category, make_recipe):
    desserts = Category.objects.create(name="Desserts", slug="desserts")
    make_recipe("Quick Soup", prep_time_minutes=5, cook_time_minutes=10, average_rating=Decimal("4.5"))
    make_recipe("Slow Soup", prep_time_minutes=30, cook_time_minutes=90, average_rating=Decimal("4.8"))
    make_recipe("Cake", recipe_category=desserts, average_rating=Decimal("3.0"))
    repo = RecipeRepository()

    assert {r.title for r in repo.filter_catalog(category_slug="soups")} == {"Quick Soup", "Slow Soup"}
    assert [r.title for r in repo.filter_catalog(max_total_time=30, sort="quickest")] == ["Quick Soup", "Cake"]
    assert {r.title for r in repo.filter_catalog(min_rating=4)} == {"Quick Soup", "Slow Soup"}
    assert [r.title for r in repo.filter_catalog(category_slug="soups", max_total_time=20)] == ["Quick Soup"]


def test_filter_catalog_falls_back_to_popular_for_unknown_sort(make_recipe):
    make_recipe("Low", average_rating=Decimal("2.0"))
    make_recipe("High", average_rating=Decimal("5.0"))
    titles = [r.title for r in RecipeRepository().filter_catalog(sort="not-a-sort")]
    assert titles == ["High", "Low"]


def test_get_detail_prefetches_related_data(make_recipe, django_assert_num_queries):
    recipe = make_recipe("Soup", ingredients=["tomato", "onion"])
    recipe.steps.create(order=1, instruction="Cook.")

    with django_assert_num_queries(4):  # recipe+category, ingredients, steps, reviews
        detail = RecipeRepository().get_detail(recipe.slug)
        names = [line.ingredient.name for line in detail.recipe_ingredients.all()]
        steps = list(detail.steps.all())
        reviews = list(detail.reviews.all())

    assert names == ["tomato", "onion"]
    assert len(steps) == 1 and reviews == []
    assert RecipeRepository().get_detail("missing") is None


def test_find_candidates_by_ingredients(make_recipe):
    make_recipe("Tomato Soup", ingredients=["tomato", "onion"])
    make_recipe("Salad", ingredients=["cucumber", "tomato"])
    make_recipe("Cake", ingredients=["flour", "sugar"])
    ids = Ingredient.objects.filter(name__in=["tomato", "onion"]).values_list("id", flat=True)

    candidates = RecipeRepository().find_candidates_by_ingredients(ids)

    assert {r.title for r in candidates} == {"Tomato Soup", "Salad"}  # distinct, no Cake
    assert RecipeRepository().find_candidates_by_ingredients([]) == []


def test_update_rating_stats(make_recipe, make_user):
    recipe = make_recipe()
    for name, rating in (("a", 5), ("b", 4), ("c", 4)):
        Review.objects.create(user=make_user(name), recipe=recipe, rating=rating)

    RecipeRepository().update_rating_stats(recipe)
    recipe.refresh_from_db()

    assert recipe.average_rating == Decimal("4.33")
    assert recipe.rating_count == 3


def test_update_rating_stats_without_reviews_resets_to_zero(make_recipe):
    recipe = make_recipe(average_rating=Decimal("4.00"), rating_count=2)
    RecipeRepository().update_rating_stats(recipe)
    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("0.00"), 0)


# --- ReviewRepository ------------------------------------------------------

def test_save_review_creates_then_updates(make_recipe, user):
    recipe = make_recipe()
    repo = ReviewRepository()

    review, created = repo.save_review(user, recipe, rating=3, comment="ok")
    assert created

    updated, created_again = repo.save_review(user, recipe, rating=5, comment="great")
    assert not created_again
    assert updated.pk == review.pk
    assert (repo.get_for(user, recipe).rating, repo.count()) == (5, 1)


def test_list_reviews_for_recipe(make_recipe, make_user):
    soup, salad = make_recipe("Soup"), make_recipe("Salad")
    repo = ReviewRepository()
    repo.save_review(make_user("a"), soup, 5)
    repo.save_review(make_user("b"), salad, 4)

    assert [r.recipe for r in repo.list_for_recipe(soup)] == [soup]


# --- FavoriteRepository ----------------------------------------------------

def test_favorite_add_remove_and_query(make_recipe, user):
    soup, salad = make_recipe("Soup"), make_recipe("Salad")
    repo = FavoriteRepository()

    assert repo.add(user, soup)[1] is True
    assert repo.add(user, soup)[1] is False  # adding twice is harmless
    repo.add(user, salad)

    assert repo.is_favorite(user, soup)
    assert repo.favorite_recipe_ids(user) == {soup.pk, salad.pk}
    assert [r.title for r in repo.list_recipes_for_user(user)] == ["Salad", "Soup"]

    assert repo.remove(user, soup) is True
    assert repo.remove(user, soup) is False
    assert not repo.is_favorite(user, soup)
