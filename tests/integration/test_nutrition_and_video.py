"""Nutrition (calories / protein / fat / carbs) and YouTube tutorials: import, rules, pages."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command
from django.urls import reverse

from apps.recipes.adapters import CsvRecipeAdapter, JsonRecipeAdapter
from apps.recipes.dto import IngredientLine, RecipeData
from apps.recipes.factories import DessertFactory, RecipeValidationError
from apps.recipes.models import Recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

VIDEO = "6CXgPVw_-0g"
SAMPLE_FILE = Path(settings.BASE_DIR) / "data" / "sample_recipes.json"


def cake(**overrides):
    values = dict(
        title="Cake", category_slug="desserts", description="Sweet.",
        prep_time_minutes=10, cook_time_minutes=30,
        ingredients=(IngredientLine("flour", Decimal("100"), "g"),), steps=("Bake.",),
    )
    values.update(overrides)
    return RecipeData(**values)


# --- Import (Adapter) ---------------------------------------------------------------

def test_json_adapter_reads_nutrition_and_video():
    item = {"title": "Cake", "category": "dessert", "description": "-", "ingredients": ["flour"],
            "video_url": f"https://youtu.be/{VIDEO}",
            "nutrition": {"calories": 450, "protein": 6, "fat": "21,5", "carbs": 58}}
    [data] = JsonRecipeAdapter([item]).get_recipes()
    assert (data.calories, data.protein_grams, data.fat_grams, data.carbs_grams) == (
        450, Decimal("6"), Decimal("21.5"), Decimal("58"))
    assert data.video_url == f"https://youtu.be/{VIDEO}"


def test_csv_adapter_reads_optional_nutrition_columns():
    text = ("title,category,description,ingredients,steps,calories,protein,fat,carbs,video_url\n"
            f"Toast,breakfast,-,1 slice bread,Toast.,180,6,4.5,30,https://youtu.be/{VIDEO}\n"
            "Plain,breakfast,-,1 slice bread,Toast.,,,,,\n")
    toast, plain = CsvRecipeAdapter(text).get_recipes()
    assert (toast.calories, toast.fat_grams) == (180, Decimal("4.5"))
    assert plain.calories is None and plain.video_url == ""


def test_adapter_reports_non_numeric_nutrition():
    adapter = JsonRecipeAdapter([{"title": "Bad", "category": "dessert", "description": "-",
                                  "ingredients": ["flour"], "nutrition": {"protein": "lots"}}])
    assert adapter.get_recipes() == []
    assert "protein must be a number" in adapter.errors[0]


# --- Factory rules ---------------------------------------------------------------------

def test_factory_saves_nutrition_and_canonical_video_url(all_categories):
    recipe = DessertFactory().create(cake(
        calories=450, protein_grams=Decimal("6"), fat_grams=Decimal("21.5"), carbs_grams=Decimal("58"),
        video_url=f"https://youtu.be/{VIDEO}?si=share",
    ))
    recipe.refresh_from_db()
    assert recipe.calories == 450 and recipe.fat_grams == Decimal("21.5")
    assert recipe.video_url == f"https://www.youtube.com/watch?v={VIDEO}"
    assert recipe.video_embed_url == f"https://www.youtube-nocookie.com/embed/{VIDEO}"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"video_url": "https://vimeo.com/123"}, "YouTube"),
        ({"calories": 6000}, "calories"),
        ({"protein_grams": Decimal("-1")}, "protein"),
        ({"carbs_grams": Decimal("1500")}, "carbs"),
    ],
)
def test_factory_rejects_invalid_nutrition_or_video(all_categories, overrides, message):
    with pytest.raises(RecipeValidationError, match=message):
        DessertFactory().create(cake(**overrides))
    assert not Recipe.objects.exists()


# --- Pages ------------------------------------------------------------------------------

@pytest.fixture
def borscht(make_recipe):
    return make_recipe("Borscht", calories=170, protein_grams=Decimal("4"), fat_grams=Decimal("8"),
                       carbs_grams=Decimal("21.5"), video_url=f"https://www.youtube.com/watch?v={VIDEO}")


def test_detail_page_shows_nutrition_and_embedded_video(client, borscht):
    html = client.get(reverse("recipes:detail", args=[borscht.slug])).content.decode()

    assert "Nutrition" in html and "per serving, approximate" in html
    assert "170 <small>kcal</small>" in html
    assert "4 <small>g</small>" in html and "21.5 <small>g</small>" in html  # 4.0 shown as 4
    assert f'src="https://www.youtube-nocookie.com/embed/{VIDEO}"' in html
    assert 'referrerpolicy="strict-origin-when-cross-origin"' in html  # YouTube needs the origin
    assert f'href="https://www.youtube.com/watch?v={VIDEO}"' in html


def test_recipe_card_shows_calories_and_macros(client, borscht):
    borscht.average_rating, borscht.rating_count = Decimal("4.5"), 1
    borscht.save()
    html = client.get(reverse("recipes:catalog")).content.decode()
    assert "<strong>170 kcal</strong>" in html
    assert "P 4" in html and "F 8" in html and "C 21.5" in html


def test_recipe_without_nutrition_or_video_hides_both_sections(client, make_recipe):
    recipe = make_recipe("Plain Soup")
    html = client.get(reverse("recipes:detail", args=[recipe.slug])).content.decode()
    assert "Nutrition" not in html and "Video tutorial" not in html and "<iframe" not in html


def test_csp_allows_only_youtube_nocookie_frames(client, db):
    csp = client.get(reverse("core:home"))["Content-Security-Policy"]
    assert "frame-src https://www.youtube-nocookie.com" in csp


# --- Sample data ------------------------------------------------------------------------

def test_every_sample_recipe_has_nutrition_and_a_video():
    call_command("seed_data", verbosity=0)
    assert not Recipe.objects.filter(calories__isnull=True).exists()
    assert not Recipe.objects.filter(protein_grams__isnull=True).exists()
    videos = list(Recipe.objects.values_list("video_url", flat=True))
    assert all(url.startswith("https://www.youtube.com/watch?v=") for url in videos)
    assert len(set(videos)) == len(videos)  # every recipe has its own tutorial


def test_sample_macros_add_up_to_the_calories():
    """4 kcal per gram of protein and carbs, 9 per gram of fat (within 8 %)."""
    for item in json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))["recipes"]:
        n = item["nutrition"]
        estimate = n["protein"] * 4 + n["fat"] * 9 + n["carbs"] * 4
        assert abs(estimate - n["calories"]) / n["calories"] < 0.08, item["title"]


def test_seed_backfills_nutrition_and_video_without_overwriting(tmp_path):
    document = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
    for item in document["recipes"]:
        item.pop("nutrition"), item.pop("video_url")
    old_file = tmp_path / "old.json"
    old_file.write_text(json.dumps(document), encoding="utf-8")

    call_command("seed_data", file=old_file, verbosity=0)
    assert not Recipe.objects.exclude(calories__isnull=True).exists()
    pancakes = Recipe.objects.get(slug="fluffy-pancakes")
    pancakes.calories = 999  # set by an admin
    pancakes.save()

    call_command("seed_data", verbosity=0)

    assert Recipe.objects.get(slug="ukrainian-borscht").calories == 170
    assert Recipe.objects.get(slug="fluffy-pancakes").calories == 999
    assert Recipe.objects.get(slug="fluffy-pancakes").video_url  # empty fields still filled
    assert not Recipe.objects.filter(video_url="").exists()


# --- Reserved slugs ---------------------------------------------------------------------

@pytest.mark.parametrize("title", ["New", "Mine", "Search"])
def test_recipe_cannot_take_a_reserved_url(make_recipe, client, title):
    recipe = make_recipe(title)
    assert recipe.slug not in Recipe.RESERVED_SLUGS
    assert client.get(reverse("recipes:detail", args=[recipe.slug])).status_code == 200
