"""Strategy pattern: matching strategies on hand-made RecipeMatch objects."""

from dataclasses import dataclass
from decimal import Decimal

import pytest

from apps.recommendations.strategies import (
    BestMatchStrategy,
    ExactMatchStrategy,
    MatchStrategy,
    PartialMatchStrategy,
    RecipeMatch,
    available_strategies,
    get_strategy,
)

pytestmark = pytest.mark.unit


@dataclass
class FakeRecipe:
    title: str
    average_rating: Decimal = Decimal("0")


def match(title, required, have, rating="0"):
    """Build a RecipeMatch: ``required`` names, ``have`` = how many of them the user has."""
    return RecipeMatch(
        recipe=FakeRecipe(title, Decimal(rating)),
        matched=tuple(required[:have]),
        missing=tuple(required[have:]),
        required_count=len(required),
        matched_required_count=have,
    )


COMPLETE = match("Complete", ["a", "b"], 2)
ALMOST = match("Almost", ["a", "b", "c", "d"], 3)  # 75 %, 1 missing
HALF = match("Half", ["a", "b"], 1)  # 50 %, 1 missing
LOW = match("Low", ["a", "b", "c", "d", "e"], 1)  # 20 %, 4 missing
NONE_REQUIRED = match("Optional only", ["a", "b"], 0)  # 0 % - user has only optional items
MATCHES = [LOW, HALF, NONE_REQUIRED, ALMOST, COMPLETE]


def titles(result):
    return [m.title for m in result]


def test_match_percent_and_completeness():
    assert ALMOST.match_percent == 75
    assert COMPLETE.is_complete and not HALF.is_complete
    assert match("Staples only", [], 0).match_percent == 100


def test_exact_match_returns_only_complete_recipes():
    assert titles(ExactMatchStrategy().select(MATCHES)) == ["Complete"]


def test_partial_match_excludes_complete_and_ranks_by_fewest_missing():
    result = PartialMatchStrategy(min_percent=0).select(MATCHES)
    assert titles(result) == ["Almost", "Half", "Low"]


def test_partial_match_respects_minimum_percent():
    assert titles(PartialMatchStrategy(min_percent=50).select(MATCHES)) == ["Almost", "Half"]


def test_partial_match_minimum_comes_from_configuration(recipehub_settings):
    recipehub_settings(partial_match_min_percent=60)
    assert PartialMatchStrategy().min_percent == 60


def test_best_match_ranks_everything_by_percentage():
    result = BestMatchStrategy().select(MATCHES)
    assert titles(result) == ["Complete", "Almost", "Half", "Low"]


def test_ties_are_broken_by_rating_then_title():
    a = match("Apple", ["x", "y"], 1, rating="3.0")
    b = match("Banana", ["x", "y"], 1, rating="4.5")
    c = match("Cherry", ["x", "y"], 1, rating="4.5")
    assert titles(BestMatchStrategy().select([a, c, b])) == ["Banana", "Cherry", "Apple"]


def test_get_strategy_by_key_and_default(recipehub_settings):
    assert isinstance(get_strategy("exact"), ExactMatchStrategy)
    assert isinstance(get_strategy("partial"), PartialMatchStrategy)
    assert isinstance(get_strategy(None), BestMatchStrategy)  # configured default
    assert isinstance(get_strategy("nonsense"), BestMatchStrategy)

    recipehub_settings(default_match_strategy="exact")
    assert isinstance(get_strategy(), ExactMatchStrategy)


def test_all_three_strategies_are_registered():
    keys = {s.key for s in available_strategies()}
    assert {"exact", "partial", "best"} <= keys
    assert all(issubclass(s, MatchStrategy) for s in available_strategies())
