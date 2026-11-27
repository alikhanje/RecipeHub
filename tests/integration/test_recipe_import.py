"""Adapter + Factory Method working together through RecipeImportService."""

from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from apps.recipes.adapters import CsvRecipeAdapter, JsonRecipeAdapter
from apps.recipes.models import Recipe
from apps.recipes.services import RecipeImportService

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

EXAMPLE_CSV = Path(settings.BASE_DIR) / "data" / "examples" / "recipes_import.csv"


def test_import_example_csv_through_adapter_and_factories(all_categories):
    report = RecipeImportService().import_from(CsvRecipeAdapter.from_file(EXAMPLE_CSV))

    assert report.errors == []
    assert sorted(report.created) == ["Hearty Lentil Soup", "Spaghetti Aglio e Olio", "Yogurt Berry Parfait"]

    pasta = Recipe.objects.get(title="Spaghetti Aglio e Olio")
    assert pasta.category.slug == "main-courses"  # "Main Course" alias resolved
    assert pasta.servings == 4  # MainCourseFactory default (column was empty)
    garlic = pasta.recipe_ingredients.get(ingredient__name="garlic")
    assert (garlic.quantity_display, garlic.note) == ("6 clove", "thinly sliced")
    assert pasta.recipe_ingredients.get(ingredient__name="parsley").is_optional

    soup = Recipe.objects.get(title="Hearty Lentil Soup")
    assert soup.servings == 6  # SoupFactory default
    assert soup.recipe_ingredients.get(ingredient__name="vegetable broth").quantity_display == "1.5 l"


def test_import_skips_existing_titles(all_categories):
    service = RecipeImportService()
    service.import_from(CsvRecipeAdapter.from_file(EXAMPLE_CSV))

    report = service.import_from(CsvRecipeAdapter.from_file(EXAMPLE_CSV))

    assert report.created == [] and len(report.skipped) == 3
    assert Recipe.objects.count() == 3


def test_import_collects_adapter_and_factory_errors(all_categories):
    document = [
        {"title": "Fine Salad", "category": "salad", "description": "Ok.", "prep_time": 5,
         "ingredients": [{"name": "tomato", "quantity": 2, "unit": "pcs"}], "steps": ["Cut."]},
        {"title": "Raw Soup", "category": "soup", "description": "No cooking.", "prep_time": 5,
         "ingredients": [{"name": "tomato"}], "steps": ["Blend."]},  # SoupFactory needs cook time
        {"title": "Cocktail", "category": "drinks", "description": "-", "prep_time": 5,
         "ingredients": [{"name": "ice"}], "steps": ["Shake."]},  # no factory
        {"title": "Broken"},  # adapter cannot translate
    ]

    report = RecipeImportService().import_from(JsonRecipeAdapter(document))

    assert report.created == ["Fine Salad"]
    assert len(report.errors) == 3
    assert any("Raw Soup" in e and "cooking time" in e for e in report.errors)
    assert any("Cocktail" in e and "drinks" in e for e in report.errors)
    assert any("Broken" in e for e in report.errors)
    assert list(Recipe.objects.values_list("title", flat=True)) == ["Fine Salad"]


def test_import_recipes_command(all_categories, capsys):
    call_command("import_recipes", str(EXAMPLE_CSV))
    output = capsys.readouterr().out
    assert "3 created" in output
    assert Recipe.objects.count() == 3


def test_import_recipes_command_rejects_unsupported_file(tmp_path):
    bad = tmp_path / "recipes.txt"
    bad.write_text("x", encoding="utf-8")
    with pytest.raises(CommandError, match="Unsupported"):
        call_command("import_recipes", str(bad))
