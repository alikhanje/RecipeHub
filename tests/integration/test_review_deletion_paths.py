"""Ratings stay correct however a review is deleted (signal -> RatingDeleted bridge)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.patterns.observer import Observer, get_event_manager
from apps.reviews.events import RatingDeleted
from apps.reviews.models import Review
from apps.reviews.services import ReviewService

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def rated(make_recipe, make_user):
    """A recipe rated 5 by "fan" and 1 by "critic" (average 3.00)."""
    recipe = make_recipe("Tomato Soup")
    fan, critic = make_user("fan"), make_user("critic")
    service = ReviewService()
    service.submit_review(fan, recipe, 5)
    service.submit_review(critic, recipe, 1)
    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("3.00"), 2)
    return recipe, fan, critic


def stats(recipe):
    recipe.refresh_from_db()
    return recipe.average_rating, recipe.rating_count


def test_deleting_a_review_directly_recalculates(rated):
    recipe, fan, critic = rated
    Review.objects.get(user=critic).delete()  # e.g. from a shell or script
    assert stats(recipe) == (Decimal("5.00"), 1)


def test_deleting_a_user_cascades_and_recalculates(rated):
    recipe, fan, critic = rated
    critic.delete()  # removes the critic's review via CASCADE
    assert stats(recipe) == (Decimal("5.00"), 1)


def test_bulk_queryset_delete_recalculates(rated):
    recipe, fan, critic = rated
    Review.objects.filter(recipe=recipe).delete()
    assert stats(recipe) == (Decimal("0.00"), 0)


def test_admin_delete_recalculates(client, rated, django_user_model):
    recipe, fan, critic = rated
    admin = django_user_model.objects.create_superuser("boss", "boss@example.com", "Admin-Pass-2026")
    client.force_login(admin)
    review = Review.objects.get(user=fan)

    response = client.post(reverse("admin:reviews_review_delete", args=[review.pk]), {"post": "yes"})

    assert response.status_code == 302
    assert stats(recipe) == (Decimal("1.00"), 1)


def test_service_delete_publishes_exactly_one_event(rated):
    recipe, fan, critic = rated
    received = []

    class Spy(Observer):
        def update(self, event):
            received.append(event)

    spy = Spy()
    get_event_manager().subscribe(RatingDeleted, spy)
    try:
        assert ReviewService().delete_review(fan, recipe) is True
    finally:
        get_event_manager().unsubscribe(RatingDeleted, spy)

    assert received == [RatingDeleted(recipe_id=recipe.pk, user_id=fan.pk)]
    assert stats(recipe) == (Decimal("1.00"), 1)


def test_deleting_a_recipe_with_reviews_works(rated):
    recipe, fan, critic = rated
    recipe.delete()  # reviews cascade first; observers must cope with the recipe going away
    assert not Review.objects.exists()
