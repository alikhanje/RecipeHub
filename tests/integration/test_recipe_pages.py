"""Integration tests (HTTP -> view -> service -> DB) for catalog, search and details."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.recipes.models import Category, RecipeStep
from apps.reviews.models import Review

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

CATALOG = reverse("recipes:catalog")
SEARCH = reverse("recipes:search")


def titles(response):
    return [recipe.title for recipe in response.context["page_obj"]]


@pytest.fixture
def catalog_data(category, make_recipe):
    desserts = Category.objects.create(name="Desserts", slug="desserts", display_order=5)
    make_recipe("Quick Soup", prep_time_minutes=5, cook_time_minutes=10,
                average_rating=Decimal("4.6"), rating_count=5)
    make_recipe("Slow Soup", prep_time_minutes=30, cook_time_minutes=120,
                average_rating=Decimal("4.9"), rating_count=2)
    make_recipe("Chocolate Cake", recipe_category=desserts, prep_time_minutes=20,
                cook_time_minutes=30, average_rating=Decimal("3.5"), rating_count=4)
    return desserts


# --- Catalog -------------------------------------------------------------------

def test_catalog_lists_all_recipes_by_popularity(client, catalog_data):
    response = client.get(CATALOG)

    assert response.status_code == 200
    assert titles(response) == ["Slow Soup", "Quick Soup", "Chocolate Cake"]
    assert b"Recipes found: 3" in response.content


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({"category": "desserts"}, ["Chocolate Cake"]),
        ({"max_time": "30"}, ["Quick Soup"]),
        ({"min_rating": "4.5"}, ["Slow Soup", "Quick Soup"]),
        ({"category": "soups", "max_time": "60"}, ["Quick Soup"]),
        ({"sort": "quickest"}, ["Quick Soup", "Chocolate Cake", "Slow Soup"]),
        ({"sort": "title"}, ["Chocolate Cake", "Quick Soup", "Slow Soup"]),
    ],
)
def test_catalog_filters(client, catalog_data, query, expected):
    assert titles(client.get(CATALOG, query)) == expected


def test_catalog_ignores_invalid_filter_values(client, catalog_data):
    response = client.get(CATALOG, {"category": "nope", "max_time": "abc", "min_rating": "9", "sort": "x"})
    assert response.status_code == 200
    assert len(titles(response)) == 3


def test_catalog_shows_active_category_heading(client, catalog_data):
    response = client.get(CATALOG, {"category": "desserts"})
    assert response.context["active_category"] == catalog_data
    assert b"<h1>Desserts</h1>" in response.content


def test_catalog_empty_state(client, catalog_data):
    response = client.get(CATALOG, {"category": "desserts", "max_time": "15"})
    assert b"No recipes match these filters." in response.content


def test_catalog_pagination_keeps_filters(client, make_recipe, recipehub_settings):
    recipehub_settings(catalog_page_size=2)
    for i in range(5):
        make_recipe(f"Soup {i}")

    first = client.get(CATALOG, {"category": "soups", "sort": "title"})
    second = client.get(CATALOG, {"category": "soups", "sort": "title", "page": "2"})
    beyond = client.get(CATALOG, {"page": "999"})

    assert titles(first) == ["Soup 0", "Soup 1"]
    assert titles(second) == ["Soup 2", "Soup 3"]
    assert beyond.context["page_obj"].number == 3  # out-of-range -> last page
    assert b"category=soups&amp;sort=title&amp;page=2" in first.content


# --- Search -----------------------------------------------------------------------

def test_search_by_name(client, catalog_data):
    response = client.get(SEARCH, {"q": "soup"})
    assert titles(response) == ["Slow Soup", "Quick Soup"]
    assert "Results for &ldquo;soup&rdquo;: 2".encode() in response.content


def test_search_without_query_shows_prompt(client, catalog_data):
    response = client.get(SEARCH)
    assert response.context["page_obj"] is None
    assert b"Type a dish name above" in response.content


def test_search_with_no_results(client, catalog_data):
    response = client.get(SEARCH, {"q": "pizza"})
    assert b"No recipes found for" in response.content


def test_search_output_is_html_escaped(client, catalog_data):
    response = client.get(SEARCH, {"q": "<script>alert(1)</script>"})
    assert b"<script>alert(1)</script>" not in response.content
    assert b"&lt;script&gt;" in response.content


def test_overlong_search_query_is_rejected_safely(client, catalog_data):
    response = client.get(SEARCH, {"q": "x" * 500})
    assert response.status_code == 200
    assert response.context["page_obj"] is None


# --- Recipe detail --------------------------------------------------------------------

@pytest.fixture
def detailed_recipe(make_recipe, make_user):
    recipe = make_recipe(
        "Tomato Soup",
        ingredients=["tomato", ("basil", {"is_optional": True, "note": "fresh"})],
        image_url="https://images.example.com/soup.jpg",
        average_rating=Decimal("4.50"),
        rating_count=2,
    )
    RecipeStep.objects.create(recipe=recipe, order=2, instruction="Blend until smooth.")
    RecipeStep.objects.create(recipe=recipe, order=1, instruction="Roast the tomatoes.")
    Review.objects.create(user=make_user("maria"), recipe=recipe, rating=5, comment="Lovely!")
    Review.objects.create(user=make_user("tom"), recipe=recipe, rating=4)
    make_recipe("Pea Soup", average_rating=Decimal("4.0"), rating_count=1)
    return recipe


def test_detail_page_shows_all_recipe_information(client, detailed_recipe):
    response = client.get(reverse("recipes:detail", args=[detailed_recipe.slug]))
    html = response.content.decode()

    assert response.status_code == 200
    assert "<h1 class=\"recipe-title\">Tomato Soup</h1>" in html
    assert "https://images.example.com/soup.jpg" in html
    assert "A recipe for Tomato Soup." in html  # description
    assert "Soups" in html  # category
    assert "10 min" in html and "20 min" in html and "30 min" in html  # prep / cook / total
    assert "Tomato" in html and "Basil" in html and "fresh" in html and "optional" in html
    assert html.index("Roast the tomatoes.") < html.index("Blend until smooth.")  # step order
    assert "Rated 4.5 out of 5" in html
    assert "maria" in html and "Lovely!" in html
    assert [r.title for r in response.context["related"]] == ["Pea Soup"]


def test_detail_page_uses_a_fixed_number_of_queries(client, detailed_recipe, django_assert_max_num_queries):
    with django_assert_max_num_queries(6):  # recipe, ingredients, steps, reviews+users, related, session
        client.get(reverse("recipes:detail", args=[detailed_recipe.slug]))


def test_unknown_recipe_returns_404(client, db):
    assert client.get(reverse("recipes:detail", args=["does-not-exist"])).status_code == 404


def test_recipe_without_photo_uses_placeholder(client, make_recipe):
    recipe = make_recipe("Plain Soup")
    response = client.get(reverse("recipes:detail", args=[recipe.slug]))
    assert b"/static/img/placeholders/soups.svg" in response.content


def test_header_links_to_new_pages(client, db):
    html = client.get(reverse("core:home")).content.decode()
    assert reverse("recipes:catalog") in html
    assert reverse("recommendations:ingredient_search") in html
    assert f'action="{reverse("recipes:search")}"' in html
