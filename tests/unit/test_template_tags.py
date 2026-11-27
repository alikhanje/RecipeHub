"""Unit tests for the recipehub_tags template helpers."""

from decimal import Decimal

import pytest
from django.http import QueryDict
from django.test import RequestFactory

from apps.core.templatetags.recipehub_tags import fill_step, minutes, query_replace, star_rating

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("value", "expected"),
    [(45, "45 min"), (60, "1 h"), (85, "1 h 25 min"), (0, "0 min"), ("x", ""), (None, "")],
)
def test_minutes_filter(value, expected):
    assert minutes(value) == expected


@pytest.mark.parametrize(
    ("value", "percent"),
    [(Decimal("4.80"), 95), (Decimal("4.33"), 85), (0, 0), (7, 100), (-1, 0), (None, 0), ("bad", 0)],
)
def test_star_rating_is_clamped_to_0_5_and_stepped(value, percent):
    assert star_rating(value)["percent"] == percent


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 0), (67, 65), (68, 70), (100, 100), (140, 100), (-3, 0), ("x", 0)],
)
def test_fill_step_rounds_to_nearest_five(value, expected):
    assert fill_step(value) == expected


def test_query_replace_keeps_other_parameters():
    request = RequestFactory().get("/recipes/", {"category": "soups", "page": "1"})
    result = QueryDict(query_replace({"request": request}, page=3))
    assert result["category"] == "soups" and result["page"] == "3"


def test_query_replace_removes_empty_values():
    request = RequestFactory().get("/recipes/", {"category": "soups", "page": "2"})
    assert query_replace({"request": request}, page=None) == "category=soups"
