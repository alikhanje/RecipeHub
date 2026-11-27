"""Strategy pattern in the application: ingredient-based recommendations."""

from decimal import Decimal

import pytest

from apps.ingredients.models import Ingredient
from apps.recommendations.services import (
    RecommendationService,
    name_variants,
    parse_ingredient_input,
)
from apps.recommendations.strategies import (
    BestMatchStrategy,
    ExactMatchStrategy,
    MatchStrategy,
    PartialMatchStrategy,
    register_strategy,
)

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

OPTIONAL = {"is_optional": True}


@pytest.fixture
def kitchen(make_recipe):
    """A small recipe collection with staples and optional ingredients."""
    make_recipe("Omelette", ingredients=["egg", "milk", "butter", "salt", ("chives", OPTIONAL)],
                average_rating=Decimal("4.0"))
    make_recipe("Pancakes", ingredients=["flour", "milk", "egg", "sugar", "butter"],
                average_rating=Decimal("4.8"))
    make_recipe("Tomato Salad", ingredients=["tomato", "onion", "salt", ("basil", OPTIONAL)],
                average_rating=Decimal("3.5"))
    make_recipe("Cake", ingredients=["flour", "sugar", "egg", "butter", "cocoa", "vanilla"])
    Ingredient.objects.filter(name="salt").update(is_staple=True)


def titles(result):
    return [m.title for m in result.matches]


# --- input parsing ------------------------------------------------------------------

def test_parse_ingredient_input_splits_normalizes_and_dedupes():
    assert parse_ingredient_input("Tomato, onion;\n  TOMATO ,, garlic ") == ["tomato", "onion", "garlic"]
    assert parse_ingredient_input(["Egg", "egg", "Milk"]) == ["egg", "milk"]


def test_parse_ingredient_input_is_capped_by_configuration(recipehub_settings):
    recipehub_settings(max_search_ingredients=2)
    assert parse_ingredient_input("a, b, c, d") == ["a", "b"]


def test_name_variants():
    assert name_variants("tomatoes")[:2] == ["tomatoes", "tomato"]
    assert "eggs" in name_variants("egg")


# --- the three strategies on real data ------------------------------------------------

def test_exact_match_lists_only_cookable_recipes(kitchen):
    result = RecommendationService(ExactMatchStrategy()).recommend("egg, milk, butter, tomato, onion")

    assert titles(result) == ["Omelette", "Tomato Salad"]
    omelette = result.matches[0]
    assert omelette.missing == ()  # salt is a staple, chives optional
    assert omelette.match_percent == 100


def test_partial_match_shows_almost_cookable_recipes(kitchen):
    result = RecommendationService(PartialMatchStrategy(min_percent=0)).recommend("egg, milk, butter, flour")

    # Pancakes miss 1 (sugar), Cake misses 3 (sugar, cocoa, vanilla); Omelette is complete -> excluded
    assert titles(result) == ["Pancakes", "Cake"]
    assert result.matches[0].missing == ("sugar",)
    assert result.matches[0].match_percent == 80


def test_best_match_ranks_by_percentage_and_shows_missing(kitchen):
    result = RecommendationService(BestMatchStrategy()).recommend("egg, milk, butter, flour")

    assert titles(result) == ["Omelette", "Pancakes", "Cake"]
    assert [m.match_percent for m in result.matches] == [100, 80, 50]
    assert result.matches[2].missing == ("sugar", "cocoa", "vanilla")


def test_switching_strategy_at_runtime_changes_results(kitchen):
    service = RecommendationService(ExactMatchStrategy())
    assert titles(service.recommend("egg, milk, butter, flour")) == ["Omelette"]

    service.set_strategy(BestMatchStrategy())
    assert titles(service.recommend("egg, milk, butter, flour")) == ["Omelette", "Pancakes", "Cake"]


def test_default_strategy_comes_from_configuration(kitchen, recipehub_settings):
    assert isinstance(RecommendationService().strategy, BestMatchStrategy)
    recipehub_settings(default_match_strategy="exact")
    assert isinstance(RecommendationService().strategy, ExactMatchStrategy)


# --- details ----------------------------------------------------------------------------

def test_staples_count_as_missing_when_not_assumed(kitchen, recipehub_settings):
    recipehub_settings(assume_staples_available=False)
    result = RecommendationService(BestMatchStrategy()).recommend("tomato, onion")
    assert result.matches[0].missing == ("salt",)


def test_optional_ingredients_are_matched_but_never_missing(kitchen):
    result = RecommendationService(BestMatchStrategy()).recommend("tomato, onion, basil")
    salad = result.matches[0]
    assert set(salad.matched) == {"tomato", "onion", "basil"}
    assert salad.missing == ()


def test_unknown_ingredients_are_reported_and_plurals_resolved(kitchen):
    result = RecommendationService().recommend("Tomatoes, eggs, dragon fruit")

    assert result.recognized == ["egg", "tomato"]
    assert result.unknown == ["dragon fruit"]


def test_empty_or_unknown_input_returns_no_matches(kitchen):
    assert RecommendationService().recommend("").matches == []
    assert RecommendationService().recommend("unobtainium").matches == []


def test_result_limit(kitchen, recipehub_settings):
    assert len(RecommendationService(BestMatchStrategy()).recommend("egg", limit=2).matches) == 2
    recipehub_settings(recommendation_limit=1)
    assert len(RecommendationService(BestMatchStrategy()).recommend("egg").matches) == 1


def test_new_strategy_can_be_plugged_in_without_changing_the_service(kitchen):
    @register_strategy
    class TopRatedStrategy(MatchStrategy):
        key = "test-top-rated"
        label = "Top rated"
        description = "Any matching recipe, best rating first."

        def select(self, matches):
            return sorted((m for m in matches if m.matched), key=lambda m: -m.rating)

    from apps.recommendations.strategies import get_strategy

    result = RecommendationService(get_strategy("test-top-rated")).recommend("egg")
    assert titles(result) == ["Pancakes", "Omelette", "Cake"]


def test_recommendation_uses_a_fixed_number_of_queries(kitchen, django_assert_max_num_queries):
    with django_assert_max_num_queries(3):  # ingredients, candidate recipes, prefetched links
        RecommendationService(BestMatchStrategy()).recommend("egg, milk, flour, tomato")
