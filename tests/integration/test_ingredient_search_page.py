"""Integration tests for the "What can I cook?" page and ingredient autocomplete."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.ingredients.models import Ingredient

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

URL = reverse("recommendations:ingredient_search")
SUGGEST = reverse("ingredients:suggest")


@pytest.fixture
def kitchen(make_recipe):
    make_recipe("Omelette", ingredients=["egg", "milk", "butter", "salt"], average_rating=Decimal("4.0"))
    make_recipe("Pancakes", ingredients=["flour", "milk", "egg", "sugar", "butter"])
    make_recipe("Tomato Salad", ingredients=["tomato", "onion", ("basil", {"is_optional": True})])
    Ingredient.objects.filter(name="salt").update(is_staple=True)


def match_titles(response):
    return [m.title for m in response.context["result"].matches]


def test_page_without_input_shows_form_only(client, kitchen):
    response = client.get(URL)
    assert response.status_code == 200
    assert response.context["result"] is None
    assert b"Find recipes" in response.content
    assert b"We assume you already have salt" in response.content


def test_best_match_results_show_percentage_and_missing(client, kitchen):
    response = client.get(URL, {"ingredients": "eggs, milk, butter, flour", "strategy": "best"})
    html = response.content.decode()

    assert match_titles(response) == ["Omelette", "Pancakes"]
    assert "100% match" in html and "80% match" in html
    assert "You have everything you need!" in html
    assert "<span class=\"label\">Missing:</span> sugar" in html


def test_strategy_selection_changes_results(client, kitchen):
    query = {"ingredients": "eggs, milk, butter, flour"}
    assert match_titles(client.get(URL, {**query, "strategy": "exact"})) == ["Omelette"]
    assert match_titles(client.get(URL, {**query, "strategy": "partial"})) == ["Pancakes"]


def test_unknown_strategy_falls_back_to_default(client, kitchen):
    response = client.get(URL, {"ingredients": "egg", "strategy": "hacker"})
    assert response.status_code == 200
    assert response.context["result"].strategy.key == "best"
    assert match_titles(response) == ["Omelette", "Pancakes"]


def test_unknown_ingredients_are_reported(client, kitchen):
    response = client.get(URL, {"ingredients": "tomato, unicorn"})
    assert b"We don't know these ingredients yet: unicorn" in response.content
    assert match_titles(response) == ["Tomato Salad"]


def test_no_recognized_ingredients(client, kitchen):
    response = client.get(URL, {"ingredients": "unicorn"})
    assert b"None of the ingredients you entered" in response.content


def test_exact_with_no_results_offers_best_match(client, kitchen):
    response = client.get(URL, {"ingredients": "flour", "strategy": "exact"})
    assert b"Try Best match" in response.content


def test_input_is_escaped(client, kitchen):
    response = client.get(URL, {"ingredients": "<img src=x onerror=alert(1)>"})
    assert b"<img src=x onerror" not in response.content


def test_suggest_endpoint_returns_matching_names(client, kitchen):
    data = client.get(SUGGEST, {"q": "Bu"}).json()
    assert data == {"results": ["butter"]}


def test_suggest_matches_any_word(client, db):
    for name in ("black pepper", "bell pepper", "peas", "tomato"):
        Ingredient.objects.create(name=name)
    assert client.get(SUGGEST, {"q": "pe"}).json()["results"] == ["bell pepper", "black pepper", "peas"]


def test_suggest_with_empty_query_and_post_method(client, kitchen):
    assert client.get(SUGGEST).json() == {"results": []}
    assert client.post(SUGGEST, {"q": "egg"}).status_code == 405
