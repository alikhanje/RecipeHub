"""Observer pattern in the application: rating events and their observers."""

import logging
from decimal import Decimal

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError

from apps.core.patterns.observer import EventManager, Observer, get_event_manager
from apps.recipes.services import RecipeQueryService
from apps.reviews.events import RatingSubmitted
from apps.reviews.models import Review
from apps.reviews.observers import (
    PopularRecipesCacheObserver,
    RatingAuditLogObserver,
    RatingRecalculationObserver,
)
from apps.reviews.services import ReviewService

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def test_observers_are_registered_at_startup_in_order():
    types = [type(o) for o in get_event_manager().observers_for(RatingSubmitted)]
    assert types == [RatingRecalculationObserver, PopularRecipesCacheObserver, RatingAuditLogObserver]


def test_submitting_rating_recalculates_recipe_rating(make_recipe, make_user):
    recipe = make_recipe()
    service = ReviewService()

    service.submit_review(make_user("a"), recipe, 5)
    service.submit_review(make_user("b"), recipe, 4)

    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("4.50"), 2)


def test_changing_a_rating_updates_instead_of_duplicating(make_recipe, user):
    recipe = make_recipe()
    service = ReviewService()

    service.submit_review(user, recipe, 2, "meh")
    service.submit_review(user, recipe, 5, "  actually great  ")

    recipe.refresh_from_db()
    assert Review.objects.count() == 1
    assert Review.objects.get().comment == "actually great"
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("5.00"), 1)


def test_new_rating_is_reflected_in_cached_popular_list(make_recipe, make_user):
    soup = make_recipe("Soup", average_rating=Decimal("4.0"), rating_count=1)
    salad = make_recipe("Salad", average_rating=Decimal("3.0"), rating_count=1)
    query = RecipeQueryService()
    assert [r.title for r in query.get_popular_recipes()] == ["Soup", "Salad"]  # now cached

    # Salad gets a perfect rating; its stats become 5.0 (only one real review).
    ReviewService().submit_review(make_user("b"), salad, 5)

    assert [r.title for r in query.get_popular_recipes()] == ["Salad", "Soup"]


def test_popular_list_is_served_from_cache_until_invalidated(make_recipe, django_assert_num_queries):
    make_recipe("Soup", average_rating=Decimal("4.0"), rating_count=1)
    query = RecipeQueryService()
    query.get_popular_recipes()

    with django_assert_num_queries(0):
        query.get_popular_recipes()


def test_rating_is_written_to_audit_log(make_recipe, user, caplog):
    recipe = make_recipe()
    with caplog.at_level(logging.INFO, logger="apps.reviews.observers"):
        ReviewService().submit_review(user, recipe, 4)
    assert f"user={user.pk} recipe={recipe.pk} stars=4" in caplog.text


def test_service_publishes_event_with_details(make_recipe, user):
    received = []

    class Spy(Observer):
        def update(self, event):
            received.append(event)

    manager = EventManager()
    manager.subscribe(RatingSubmitted, Spy())
    recipe = make_recipe()
    service = ReviewService(event_manager=manager)

    service.submit_review(user, recipe, 3)
    service.submit_review(user, recipe, 4)

    assert received == [
        RatingSubmitted(recipe_id=recipe.pk, user_id=user.pk, rating=3, is_new=True),
        RatingSubmitted(recipe_id=recipe.pk, user_id=user.pk, rating=4, is_new=False),
    ]


def test_failing_observer_rolls_back_the_review(make_recipe, user):
    class Failing(Observer):
        def update(self, event):
            raise RuntimeError("observer failed")

    manager = EventManager()
    manager.subscribe(RatingSubmitted, Failing())

    with pytest.raises(RuntimeError):
        ReviewService(event_manager=manager).submit_review(user, make_recipe(), 5)
    assert not Review.objects.exists()


def test_anonymous_user_cannot_rate(make_recipe):
    with pytest.raises(PermissionDenied):
        ReviewService().submit_review(AnonymousUser(), make_recipe(), 5)
    assert not Review.objects.exists()


@pytest.mark.parametrize("rating", [0, 6, "5", 4.5, True, None])
def test_invalid_rating_is_rejected(make_recipe, user, rating):
    with pytest.raises(ValidationError):
        ReviewService().submit_review(user, make_recipe(), rating)


def test_overlong_comment_is_rejected(make_recipe, user):
    with pytest.raises(ValidationError):
        ReviewService().submit_review(user, make_recipe(), 5, "x" * 2001)
