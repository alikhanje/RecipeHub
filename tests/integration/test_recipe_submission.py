"""Users sharing their own recipes: form, Factory rules, ownership, deletion."""

import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from PIL import Image

from apps.recipes import forms as recipe_forms
from apps.recipes.models import Recipe
from apps.recommendations.services import RecommendationService
from apps.recommendations.strategies import ExactMatchStrategy

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

SUBMIT = reverse("recipes:submit")
MINE = reverse("recipes:mine")
VIDEO = "6CXgPVw_-0g"


def png(name="dish.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), "orange").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def form_data(**overrides):
    data = {
        "title": "Garlic Butter Shrimp Pasta",
        "category": "main-courses",
        "description": "Quick weeknight pasta with shrimp in garlic butter.",
        "prep_time": "10",
        "cook_time": "15",
        "servings": "2",
        "difficulty": "easy",
        "ingredients": "200 g pasta\n250 g shrimp, peeled\n4 cloves garlic, minced\n3 tbsp butter\n"
                       "salt\n2 tbsp parsley, chopped (optional)",
        "steps": "Cook the pasta.\n\nFry the shrimp in butter.\nToss everything together.",
        "video_url": f"https://youtu.be/{VIDEO}",
        "calories": "620",
        "protein": "38",
        "fat": "22.5",
        "carbs": "70",
    }
    data.update(overrides)
    return data


# --- Access ----------------------------------------------------------------------------

def test_submit_page_requires_login(client):
    response = client.get(SUBMIT)
    assert response.status_code == 302
    assert response.url == f"{reverse('users:login')}?next={SUBMIT}"


def test_submit_page_renders_for_logged_in_user(client, user, all_categories):
    client.force_login(user)
    html = client.get(SUBMIT).content.decode()
    assert "Share a recipe" in html and 'enctype="multipart/form-data"' in html
    for slug in all_categories:
        assert f'value="{slug}"' in html


def test_header_offers_add_recipe_only_when_logged_in(client, user):
    assert SUBMIT not in client.get(reverse("core:home")).content.decode()
    client.force_login(user)
    assert SUBMIT in client.get(reverse("core:home")).content.decode()


# --- Successful submission --------------------------------------------------------------

def test_valid_submission_creates_complete_recipe(client, user, all_categories):
    client.force_login(user)
    response = client.post(SUBMIT, form_data(), follow=True)

    recipe = Recipe.objects.get(title="Garlic Butter Shrimp Pasta")
    assert response.redirect_chain[-1][0] == reverse("recipes:detail", args=[recipe.slug])
    assert "has been published" in response.content.decode()
    assert recipe.author == user
    assert recipe.category.slug == "main-courses"
    assert (recipe.prep_time_minutes, recipe.cook_time_minutes, recipe.servings) == (10, 15, 2)
    lines = {l.ingredient.name: l for l in recipe.recipe_ingredients.select_related("ingredient")}
    assert lines["shrimp"].quantity_display == "250 g" and lines["shrimp"].note == "peeled"
    assert lines["garlic"].unit == "clove"
    assert lines["salt"].quantity is None
    assert lines["parsley"].is_optional
    assert [s.instruction for s in recipe.steps.all()] == [
        "Cook the pasta.", "Fry the shrimp in butter.", "Toss everything together."]  # blank lines dropped
    assert (recipe.calories, recipe.fat_grams) == (620, Decimal("22.5"))
    assert recipe.video_url == f"https://www.youtube.com/watch?v={VIDEO}"


def test_submission_with_photo_upload(client, user, all_categories, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(user)
    client.post(SUBMIT, {**form_data(), "image": png()})

    recipe = Recipe.objects.get()
    assert recipe.image.name.startswith("recipes/")
    assert (tmp_path / recipe.image.name).is_file()
    assert recipe.image_src == f"/media/{recipe.image.name}"


def test_optional_fields_can_be_left_empty(client, user, all_categories):
    client.force_login(user)
    client.post(SUBMIT, form_data(video_url="", calories="", protein="", fat="", carbs=""))
    recipe = Recipe.objects.get()
    assert recipe.calories is None and recipe.video_url == "" and not recipe.image


def test_submitted_recipe_is_found_by_ingredient_search(client, user, all_categories):
    client.force_login(user)
    client.post(SUBMIT, form_data())
    result = RecommendationService(ExactMatchStrategy()).recommend("pasta, shrimp, garlic, butter, salt")
    assert [m.title for m in result.matches] == ["Garlic Butter Shrimp Pasta"]


# --- Validation ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"ingredients": "200 g pasta\n200 g"}, "Line 2"),
        ({"ingredients": "   "}, "This field is required"),
        ({"steps": ""}, "This field is required"),
        ({"video_url": "https://vimeo.com/123"}, "YouTube video"),
        ({"category": "drinks"}, "Select a valid choice"),
        ({"calories": "9000"}, "less than or equal to 5000"),
        ({"prep_time": "-5"}, "greater than or equal to 0"),
        ({"title": ""}, "This field is required"),
    ],
)
def test_invalid_submission_shows_errors_and_saves_nothing(client, user, all_categories, overrides, message):
    client.force_login(user)
    response = client.post(SUBMIT, form_data(**overrides))
    assert response.status_code == 200
    assert message in response.content.decode()
    assert not Recipe.objects.exists()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"ingredients": "\n".join(f"{n} g ingredient{n}" for n in range(1, 42))}, "at most 40 ingredients"),
        ({"steps": "\n".join(f"Step {n}." for n in range(31))}, "at most 30 steps"),
        ({"steps": "x" * 1001}, "at most 1000 characters"),
    ],
)
def test_size_limits(client, user, all_categories, overrides, message):
    client.force_login(user)
    assert message in client.post(SUBMIT, form_data(**overrides)).content.decode()
    assert not Recipe.objects.exists()


def test_service_rejects_anonymous_users(all_categories):
    from django.contrib.auth.models import AnonymousUser
    from django.core.exceptions import PermissionDenied

    from apps.recipes.services import RecipeSubmissionService

    form = recipe_forms.RecipeSubmissionForm(form_data())
    assert form.is_valid()
    with pytest.raises(PermissionDenied):
        RecipeSubmissionService().submit(AnonymousUser(), form.to_recipe_data())


def test_deleting_unknown_recipe_is_404(client, user):
    client.force_login(user)
    assert client.post(reverse("recipes:delete", args=["no-such-recipe"])).status_code == 404


def test_category_rule_from_factory_is_shown(client, user, all_categories):
    """Factory Method: soups must have a cooking time - same rule as for imports."""
    client.force_login(user)
    response = client.post(SUBMIT, form_data(category="soups", cook_time="0"))
    assert "Soups recipes need a cooking time." in response.content.decode()
    assert not Recipe.objects.exists()


def test_duplicate_ingredient_rule_from_factory_is_shown(client, user, all_categories):
    client.force_login(user)
    response = client.post(SUBMIT, form_data(ingredients="200 g pasta\n100 g pasta"))
    assert "is listed twice" in response.content.decode()


def test_oversized_photo_is_rejected(client, user, all_categories, monkeypatch):
    monkeypatch.setattr(recipe_forms, "MAX_UPLOAD_BYTES", 10)
    client.force_login(user)
    response = client.post(SUBMIT, {**form_data(), "image": png()})
    assert "larger than 5 MB" in response.content.decode()
    assert not Recipe.objects.exists()


def test_non_image_upload_is_rejected(client, user, all_categories):
    client.force_login(user)
    fake = SimpleUploadedFile("dish.png", b"<?php echo 'not an image'; ?>", content_type="image/png")
    response = client.post(SUBMIT, {**form_data(), "image": fake})
    assert "Upload a valid image" in response.content.decode()
    assert not Recipe.objects.exists()


def test_submission_is_csrf_protected(user, all_categories):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert strict.post(SUBMIT, form_data()).status_code == 403


# --- My recipes and deletion ------------------------------------------------------------------

@pytest.fixture
def shared(client, make_user, all_categories):
    """Alice shares one recipe; returns (alice, recipe)."""
    alice = make_user("alice")
    client.force_login(alice)
    client.post(SUBMIT, form_data())
    client.logout()
    return alice, Recipe.objects.get()


def test_my_recipes_lists_only_own_recipes(client, shared, make_user, make_recipe):
    alice, recipe = shared
    make_recipe("Someone else's soup")
    client.force_login(alice)
    response = client.get(MINE)
    assert [r.title for r in response.context["recipes"]] == [recipe.title]

    client.force_login(make_user("bob"))
    assert list(client.get(MINE).context["recipes"]) == []


def test_detail_page_shows_author_and_delete_button_only_to_author(client, shared, make_user):
    alice, recipe = shared
    url = reverse("recipes:detail", args=[recipe.slug])

    assert "Shared by <strong>alice</strong>" in client.get(url).content.decode()
    assert "Delete this recipe" not in client.get(url).content.decode()

    client.force_login(make_user("bob"))
    assert "Delete this recipe" not in client.get(url).content.decode()

    client.force_login(alice)
    html = client.get(url).content.decode()
    assert "Delete this recipe" in html and "data-confirm=" in html


def test_author_can_delete_own_recipe(client, shared, settings, tmp_path):
    alice, recipe = shared
    client.force_login(alice)
    response = client.post(reverse("recipes:delete", args=[recipe.slug]), follow=True)
    assert response.redirect_chain[-1][0] == MINE
    assert "has been deleted" in response.content.decode()
    assert not Recipe.objects.exists()


def test_deleting_removes_the_uploaded_photo(client, user, all_categories, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(user)
    client.post(SUBMIT, {**form_data(), "image": png()})
    photo = tmp_path / Recipe.objects.get().image.name
    assert photo.is_file()

    client.post(reverse("recipes:delete", args=[Recipe.objects.get().slug]))
    assert not photo.exists()


def test_other_users_cannot_delete(client, shared, make_user):
    alice, recipe = shared
    client.force_login(make_user("bob"))
    assert client.post(reverse("recipes:delete", args=[recipe.slug])).status_code == 403
    assert Recipe.objects.exists()


def test_sample_recipes_cannot_be_deleted_by_users(client, user, make_recipe):
    recipe = make_recipe("Sample Soup")  # no author
    client.force_login(user)
    assert client.post(reverse("recipes:delete", args=[recipe.slug])).status_code == 403


def test_staff_can_delete_any_recipe(client, shared, django_user_model):
    alice, recipe = shared
    staff = django_user_model.objects.create_user("mod", "mod@example.com", "Mod-Pass-2026", is_staff=True)
    client.force_login(staff)
    client.post(reverse("recipes:delete", args=[recipe.slug]))
    assert not Recipe.objects.exists()


def test_delete_requires_post_and_login(client, shared):
    alice, recipe = shared
    url = reverse("recipes:delete", args=[recipe.slug])
    anonymous = client.post(url)
    assert anonymous.status_code == 302 and anonymous.url.startswith(reverse("users:login"))
    client.force_login(alice)
    assert client.get(url).status_code == 405
    assert Recipe.objects.exists()


def test_recipe_survives_when_author_account_is_deleted(shared):
    alice, recipe = shared
    alice.delete()
    recipe.refresh_from_db()
    assert recipe.author is None  # SET_NULL keeps the recipe
