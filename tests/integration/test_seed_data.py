"""Integration tests for the ``seed_data`` management command."""

import json
import logging
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command

from apps.ingredients.models import Ingredient
from apps.recipes.models import Category, Recipe
from apps.reviews.models import Review

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

SAMPLE_FILE = Path(settings.BASE_DIR) / "data" / "sample_recipes.json"
SAMPLE_RECIPES = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["recipes"]
EXPECTED_TOTAL = len(SAMPLE_RECIPES)


def test_sample_file_has_50_to_60_recipes_evenly_spread():
    assert 50 <= EXPECTED_TOTAL <= 60
    per_category = {}
    for recipe in SAMPLE_RECIPES:
        per_category[recipe["category"]] = per_category.get(recipe["category"], 0) + 1
    assert len(per_category) == 6
    assert len(set(per_category.values())) == 1  # same number in every category
    assert len({r["title"].lower() for r in SAMPLE_RECIPES}) == EXPECTED_TOTAL  # no duplicate titles


def test_seed_loads_sample_data_and_is_idempotent():
    call_command("seed_data", verbosity=0)
    counts = (Category.objects.count(), Recipe.objects.count(), Review.objects.count())

    call_command("seed_data", verbosity=0)  # second run must not duplicate anything

    assert counts == (Category.objects.count(), Recipe.objects.count(), Review.objects.count())
    assert Category.objects.count() == 6
    assert Recipe.objects.count() == EXPECTED_TOTAL  # every recipe passed its factory's rules
    for category in Category.objects.all():
        assert category.recipes.count() == EXPECTED_TOTAL // 6


def test_seed_marks_staples_and_computes_ratings():
    call_command("seed_data", verbosity=0)

    assert set(Ingredient.objects.filter(is_staple=True).values_list("name", flat=True)) == {
        "salt", "black pepper", "water",
    }
    borscht = Recipe.objects.get(slug="ukrainian-borscht")
    assert borscht.rating_count == 5
    assert str(borscht.average_rating) == "4.80"
    assert borscht.steps.count() == 5

    panna_cotta = Recipe.objects.get(slug="vanilla-panna-cotta")
    assert panna_cotta.rating_count == 0


def test_every_sample_recipe_has_a_photo_url():
    call_command("seed_data", verbosity=0)
    urls = list(Recipe.objects.values_list("image_url", flat=True))
    assert len(urls) == EXPECTED_TOTAL
    assert all(url.startswith("https://images.unsplash.com/photo-") for url in urls)
    assert len(set(urls)) == EXPECTED_TOTAL  # every recipe has its own picture


def test_every_sample_recipe_is_complete():
    """Name, description, category, quantities, steps and cooking time for every recipe."""
    call_command("seed_data", verbosity=0)
    for recipe in Recipe.objects.prefetch_related("recipe_ingredients", "steps"):
        assert recipe.description, recipe.title
        assert recipe.total_time_minutes > 0, recipe.title
        assert recipe.recipe_ingredients.count() >= 4, recipe.title
        assert recipe.steps.count() >= 3, recipe.title
        assert any(line.quantity for line in recipe.recipe_ingredients.all()), recipe.title


def test_seed_output_is_quiet_by_default_and_detailed_with_verbosity_2(caplog):
    with caplog.at_level(logging.INFO, logger="apps.reviews.observers"):
        call_command("seed_data", verbosity=1)
    assert "Rating created" not in caplog.text
    assert logging.getLogger("apps.reviews.observers").level == logging.NOTSET  # restored

    Review.objects.all().delete()
    Recipe.objects.all().delete()
    with caplog.at_level(logging.INFO, logger="apps.reviews.observers"):
        call_command("seed_data", verbosity=2)
    assert "Rating created" in caplog.text


def test_sample_reviewers_cannot_log_in():
    call_command("seed_data", verbosity=0)
    reviewer = Review.objects.first().user
    assert not reviewer.has_usable_password()
