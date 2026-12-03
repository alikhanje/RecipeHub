"""Home page sections, error pages and shared layout."""

from decimal import Decimal

import pytest
from django.core.management import call_command
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.views import QUICK_INGREDIENT_SETS
from apps.recipes.models import Category
from apps.recipes.repositories import CategoryRepository
from apps.recommendations.services import RecommendationService
from apps.recommendations.strategies import ExactMatchStrategy

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

HOME = reverse("core:home")


@pytest.fixture
def rated_recipes(make_recipe):
    make_recipe("Good Soup", average_rating=Decimal("4.2"), rating_count=3,
                image_url="https://images.example.com/good.jpg")
    make_recipe("Best Soup", average_rating=Decimal("4.9"), rating_count=8,
                image_url="https://images.example.com/best.jpg")
    make_recipe("Unrated Soup")


def test_home_page_has_all_sections(client, rated_recipes):
    html = client.get(HOME).content.decode()

    assert "Discover recipes you can cook" in html  # hero headline
    assert f'action="{reverse("recommendations:ingredient_search")}"' in html  # ingredient search
    assert 'name="ingredients"' in html
    assert "Popular recipes" in html
    assert "Food categories" in html
    assert "Find recipes by ingredients" in html
    assert 'class="site-footer"' in html


def test_popular_recipes_are_ranked_and_unrated_ones_skipped(client, rated_recipes):
    response = client.get(HOME)
    assert [r.title for r in response.context["popular_recipes"]] == ["Best Soup", "Good Soup"]
    assert [r.title for r in response.context["hero_recipes"]] == ["Best Soup", "Good Soup"]


def test_popular_list_respects_configured_limit(client, make_recipe, recipehub_settings):
    recipehub_settings(popular_recipes_limit=2)
    for i in range(4):
        make_recipe(f"Soup {i}", average_rating=Decimal("4.0"), rating_count=1)
    assert len(client.get(HOME).context["popular_recipes"]) == 2


def test_home_without_ratings_shows_empty_state(client, make_recipe):
    make_recipe("Lonely Soup")
    assert b"No rated recipes yet" in client.get(HOME).content


def test_categories_show_counts_and_top_recipe_photo(client, rated_recipes):
    Category.objects.create(name="Desserts", slug="desserts", display_order=9)
    categories = client.get(HOME).context["categories"]

    soups, desserts = categories
    assert (soups.recipe_count, soups.cover_src) == (3, "https://images.example.com/best.jpg")
    assert (desserts.recipe_count, desserts.cover_src) == (0, "/static/img/placeholders/desserts.svg")


def test_category_covers_are_loaded_in_one_query(rated_recipes, django_assert_num_queries):
    with django_assert_num_queries(1):
        covers = [c.cover_src for c in CategoryRepository().list_with_covers()]
    assert covers == ["https://images.example.com/best.jpg"]


def test_category_tiles_link_to_filtered_catalog(client, rated_recipes):
    assert f'href="{reverse("recipes:catalog")}?category=soups"'.encode() in client.get(HOME).content


def test_popular_recipes_are_cached_between_requests(client, rated_recipes, django_assert_max_num_queries):
    client.get(HOME)  # fills the cache
    with django_assert_max_num_queries(1):  # only the categories query remains
        client.get(HOME)


def test_images_carry_a_local_fallback(client, rated_recipes):
    html = client.get(HOME).content.decode()
    assert 'data-fallback="/static/img/placeholders/soups.svg"' in html


def test_quick_start_links_are_prefilled(client, rated_recipes):
    html = client.get(HOME).content.decode()
    for quick in QUICK_INGREDIENT_SETS:
        assert str(quick["label"]) in html
    assert "?ingredients=eggs%2C%20milk%2C%20butter%2C%20flour&amp;strategy=best" in html


def test_each_quick_start_set_fully_matches_a_sample_recipe():
    """The home page promises every quick start finds something you can cook now."""
    call_command("seed_data", verbosity=0)
    for quick in QUICK_INGREDIENT_SETS:
        result = RecommendationService(ExactMatchStrategy()).recommend(quick["ingredients"])
        assert result.matches, quick["label"]
        assert result.unknown == [], quick["label"]


# --- Shared layout and error pages ---------------------------------------------------

def test_layout_has_skip_link_favicon_and_footer_links(client, db):
    html = client.get(HOME).content.decode()
    assert 'class="skip-link" href="#main"' in html
    assert "img/favicon.svg" in html
    assert f'{reverse("recipes:catalog")}?category=breakfast' in html
    assert "unsplash.com" in html


def test_footer_account_links_follow_login_state(client, user):
    assert reverse("users:signup") in client.get(HOME).content.decode()
    client.force_login(user)
    html = client.get(HOME).content.decode()
    assert reverse("users:favorites") in html


def test_custom_404_page(client, db):
    response = client.get("/this/page/does/not/exist/")
    assert response.status_code == 404
    assert b"This recipe seems to have been eaten" in response.content
    assert b'class="site-header"' in response.content  # uses the normal layout


def test_500_page_renders_without_context():
    html = render_to_string("500.html")
    assert "Something burnt in the kitchen" in html
    assert "/static/css/main.css" in html
