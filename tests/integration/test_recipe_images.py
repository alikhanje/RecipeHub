"""Recipe pictures: image_url through adapters, factories and the seed command."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command

from apps.recipes.adapters import CsvRecipeAdapter, JsonRecipeAdapter
from apps.recipes.dto import IngredientLine, RecipeData
from apps.recipes.factories import DessertFactory, RecipeValidationError
from apps.recipes.models import Category, Recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

PHOTO = "https://images.example.com/photos/cake.jpg"


def test_image_src_prefers_url_then_category_placeholder(make_recipe):
    with_photo = make_recipe("With photo", image_url=PHOTO)
    without_photo = make_recipe("Without photo")  # category fixture = soups
    other = Category.objects.create(name="Drinks", slug="drinks")
    unknown_category = make_recipe("Lemonade", recipe_category=other)

    assert with_photo.image_src == PHOTO
    assert without_photo.image_src == "/static/img/placeholders/soups.svg"
    assert unknown_category.image_src == "/static/img/placeholders/recipe.svg"


def test_every_placeholder_file_exists():
    folder = Path(settings.BASE_DIR) / "static" / "img" / "placeholders"
    for name in ("main-courses", "soups", "salads", "appetizers", "desserts", "breakfast", "recipe"):
        assert (folder / f"{name}.svg").is_file()


def test_adapters_read_image_url():
    json_recipe = {"title": "Cake", "category": "dessert", "description": "-",
                   "ingredients": ["flour"], "image": PHOTO}
    csv_text = (
        "title,category,description,ingredients,steps,image_url\n"
        f"Cake,dessert,-,flour,Bake.,{PHOTO}\n"
    )
    assert JsonRecipeAdapter([json_recipe]).get_recipes()[0].image_url == PHOTO
    assert CsvRecipeAdapter(csv_text).get_recipes()[0].image_url == PHOTO


def _cake(**overrides):
    values = dict(
        title="Cake", category_slug="desserts", description="Sweet.",
        prep_time_minutes=10, cook_time_minutes=30,
        ingredients=(IngredientLine("flour", Decimal("100"), "g"),), steps=("Bake.",),
    )
    values.update(overrides)
    return RecipeData(**values)


def test_factory_saves_image_url(all_categories):
    recipe = DessertFactory().create(_cake(image_url=PHOTO))
    assert Recipe.objects.get(pk=recipe.pk).image_url == PHOTO


@pytest.mark.parametrize("bad_url", ["javascript:alert(1)", "ftp://example.com/a.jpg", "not a url"])
def test_factory_rejects_non_web_image_urls(all_categories, bad_url):
    with pytest.raises(RecipeValidationError, match="image URL"):
        DessertFactory().create(_cake(image_url=bad_url))


def test_seed_backfills_missing_images_without_overwriting(tmp_path):
    """A database seeded before photos existed gets them on the next seed run."""
    source = Path(settings.BASE_DIR) / "data" / "sample_recipes.json"
    document = json.loads(source.read_text(encoding="utf-8"))
    for item in document["recipes"]:
        item.pop("image_url", None)
    old_file = tmp_path / "without_images.json"
    old_file.write_text(json.dumps(document), encoding="utf-8")

    call_command("seed_data", file=old_file, verbosity=0)
    assert not Recipe.objects.exclude(image_url="").exists()
    pancakes = Recipe.objects.get(slug="fluffy-pancakes")
    pancakes.image_url = "https://images.example.com/custom.jpg"  # chosen by an admin
    pancakes.save()

    call_command("seed_data", verbosity=0)  # the real file, with photos

    assert Recipe.objects.get(slug="ukrainian-borscht").image_url.startswith("https://images.unsplash.com/")
    assert Recipe.objects.get(slug="fluffy-pancakes").image_url == "https://images.example.com/custom.jpg"
    assert not Recipe.objects.filter(image_url="").exists()
    assert Recipe.objects.count() == len(document["recipes"])  # still no duplicates
