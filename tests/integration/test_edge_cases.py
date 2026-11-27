"""Edge cases found by the coverage report (Stage 7)."""

import io
import json
from decimal import Decimal

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.urls import reverse
from PIL import Image

from apps.ingredients.models import Ingredient
from apps.recipes.dto import IngredientLine, RecipeData
from apps.recipes.factories import DessertFactory, RecipeFactoryProvider, RecipeValidationError
from apps.recipes.models import Category, RecipeIngredient, RecipeStep
from apps.recommendations.strategies import get_strategy
from apps.reviews.models import Review
from apps.users.models import Favorite

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def png_upload(name="photo.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "green").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


# --- Uploaded images win over URLs ---------------------------------------------------

def test_uploaded_recipe_image_takes_priority_over_url(make_recipe, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    recipe = make_recipe("Soup", image_url="https://images.example.com/soup.jpg")
    recipe.image = png_upload()
    recipe.save()

    assert recipe.image_src == "/media/recipes/photo.png"  # upload, not the URL


def test_uploaded_category_image_is_used_as_cover(category, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    category.image = png_upload("soups.png")
    category.save()
    assert category.cover_src.endswith(".png")


# --- Validation rules ------------------------------------------------------------------

def _data(**overrides):
    values = dict(title="Cake", category_slug="desserts", description="Sweet.",
                  prep_time_minutes=10, cook_time_minutes=30,
                  ingredients=(IngredientLine("flour", Decimal("1"), "g"),), steps=("Bake.",))
    values.update(overrides)
    return RecipeData(**values)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"prep_time_minutes": -5}, "negative"),
        ({"ingredients": (IngredientLine("   "),)}, "empty"),
    ],
)
def test_more_factory_validation(all_categories, overrides, message):
    with pytest.raises(RecipeValidationError, match=message):
        DessertFactory().create(_data(**overrides))


def test_provider_lists_all_six_categories():
    assert sorted(RecipeFactoryProvider.supported_categories()) == [
        "appetizers", "breakfast", "desserts", "main-courses", "salads", "soups",
    ]


def test_unknown_default_strategy_fails_loudly(recipehub_settings):
    recipehub_settings(default_match_strategy="does-not-exist")
    with pytest.raises(ImproperlyConfigured):
        get_strategy()


def test_negative_cache_time_is_rejected(recipehub_settings):
    with pytest.raises(ImproperlyConfigured):
        recipehub_settings(popular_cache_seconds=-1)


def test_ingredient_form_validation_normalizes_name(db):
    """Admin forms call clean() before checking uniqueness."""
    Ingredient.objects.create(name="tomato")
    duplicate = Ingredient(name="  TOMATO ")
    with pytest.raises(Exception, match="already exists"):
        duplicate.full_clean()


# --- Management commands -------------------------------------------------------------

def test_seed_with_unreadable_file_raises_command_error(tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(CommandError, match="Cannot read"):
        call_command("seed_data", file=broken)


def test_seed_reports_invalid_recipes_as_warnings(tmp_path, capsys):
    document = {
        "categories": [{"slug": "soups", "name": "Soups"}],
        "recipes": [{"title": "Cold Soup", "category": "soups", "description": "No cooking.",
                     "prep_time": 5, "ingredients": ["1 tomato"], "steps": ["Blend."]}],
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    call_command("seed_data", file=path)

    captured = capsys.readouterr()
    assert "cooking time" in captured.err  # SoupFactory rule reported, not crashed
    assert "0 created" in captured.out


def test_import_command_reports_skipped_and_errors(all_categories, tmp_path, capsys):
    rows = (
        "title,category,description,prep_time,cook_time,ingredients,steps\n"
        "Toast,breakfast,Simple.,2,3,1 slice bread,Toast it.\n"
        "Toast,breakfast,Duplicate.,2,3,1 slice bread,Toast it.\n"
        "Drink,drinks,Unknown category.,2,0,water,Pour.\n"
    )
    path = tmp_path / "recipes.csv"
    path.write_text(rows, encoding="utf-8")

    call_command("import_recipes", str(path))

    captured = capsys.readouterr()
    assert "+ Toast" in captured.out
    assert "= Toast (already exists)" in captured.out
    assert "! Drink" in captured.err


# --- Access rules -----------------------------------------------------------------------

def test_anonymous_review_delete_redirects_to_login(client, make_recipe):
    recipe = make_recipe()
    response = client.post(reverse("reviews:delete", args=[recipe.slug]))
    assert response.status_code == 302
    assert response.url.startswith(reverse("users:login"))


# --- Readable names in the admin ---------------------------------------------------------

def test_string_representations(make_recipe, user):
    recipe = make_recipe("Tomato Soup", ingredients=[("salt", {"quantity": None})])
    step = RecipeStep.objects.create(recipe=recipe, order=1, instruction="Cook.")
    review = Review.objects.create(user=user, recipe=recipe, rating=4)
    favorite = Favorite.objects.create(user=user, recipe=recipe)

    assert str(recipe.category) == "Soups"
    assert str(Ingredient.objects.get(name="salt")) == "salt"
    assert str(RecipeIngredient.objects.get()) == "to taste salt"
    assert str(step) == "Tomato Soup - step 1"
    assert str(review) == "alice -> Tomato Soup: 4/5"
    assert str(favorite) == "alice * Tomato Soup"
    assert str(user) == "alice"
