"""Rating and review functionality through the HTTP views (and the Observer chain)."""

import re
from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.patterns.observer import get_event_manager
from apps.reviews.events import RatingDeleted, RatingSubmitted
from apps.reviews.models import Review
from apps.reviews.observers import RatingRecalculationObserver

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def recipe(make_recipe):
    return make_recipe("Tomato Soup")


def submit_url(recipe):
    return reverse("reviews:submit", args=[recipe.slug])


def detail_url(recipe):
    return reverse("recipes:detail", args=[recipe.slug])


def test_anonymous_user_is_sent_to_login_and_nothing_is_saved(client, recipe):
    response = client.post(submit_url(recipe), {"rating": "5"})

    assert response.status_code == 302
    assert response.url.startswith(reverse("users:login"))
    assert f"next={detail_url(recipe)}" in response.url  # returns to the recipe afterwards
    assert not Review.objects.exists()


def test_review_endpoints_only_accept_post(client, user, recipe):
    client.force_login(user)
    assert client.get(submit_url(recipe)).status_code == 405
    assert client.get(reverse("reviews:delete", args=[recipe.slug])).status_code == 405


def test_submitting_a_review_saves_it_and_updates_the_rating(client, user, recipe):
    client.force_login(user)
    response = client.post(submit_url(recipe), {"rating": "4", "comment": "Very nice"}, follow=True)

    review = Review.objects.get()
    assert (review.user, review.rating, review.comment) == (user, 4, "Very nice")
    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("4.00"), 1)  # via observers
    assert b"Your review has been saved" in response.content
    assert response.redirect_chain[-1][0] == detail_url(recipe) + "#reviews"


def test_second_submission_updates_the_single_review(client, make_user, recipe):
    other = make_user("bob")
    Review.objects.create(user=other, recipe=recipe, rating=2)
    me = make_user("me")
    client.force_login(me)

    client.post(submit_url(recipe), {"rating": "3"})
    client.post(submit_url(recipe), {"rating": "5", "comment": "Changed my mind"})

    assert Review.objects.filter(user=me).count() == 1
    assert Review.objects.get(user=me).rating == 5
    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("3.50"), 2)


@pytest.mark.parametrize("data", [{}, {"rating": "0"}, {"rating": "6"}, {"rating": "abc"},
                                  {"rating": "5", "comment": "x" * 2001}])
def test_invalid_review_is_rejected_with_message(client, user, recipe, data):
    client.force_login(user)
    response = client.post(submit_url(recipe), data, follow=True)

    assert not Review.objects.exists()
    assert b"Your review was not saved" in response.content


def test_deleting_own_review_recalculates_rating(client, make_user, recipe):
    Review.objects.create(user=make_user("bob"), recipe=recipe, rating=2)
    me = make_user("me")
    client.force_login(me)
    client.post(submit_url(recipe), {"rating": "5"})

    response = client.post(reverse("reviews:delete", args=[recipe.slug]), follow=True)

    assert not Review.objects.filter(user=me).exists()
    assert Review.objects.count() == 1  # other user's review untouched
    recipe.refresh_from_db()
    assert (recipe.average_rating, recipe.rating_count) == (Decimal("2.00"), 1)
    assert b"Your review has been deleted" in response.content


def test_review_for_unknown_recipe_is_404(client, user):
    client.force_login(user)
    assert client.post(reverse("reviews:submit", args=["nope"]), {"rating": "5"}).status_code == 404


def test_review_form_is_csrf_protected(user, recipe):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert strict.post(submit_url(recipe), {"rating": "5"}).status_code == 403
    assert not Review.objects.exists()


def test_rating_deleted_event_has_the_same_observers():
    manager = get_event_manager()
    submitted = [type(o) for o in manager.observers_for(RatingSubmitted)]
    deleted = [type(o) for o in manager.observers_for(RatingDeleted)]
    assert submitted == deleted
    assert RatingRecalculationObserver in deleted


# --- Detail page states ------------------------------------------------------------

def test_detail_page_asks_anonymous_users_to_log_in(client, recipe):
    html = client.get(detail_url(recipe)).content.decode()
    assert "to rate this recipe and leave a review" in html
    assert f"{reverse('users:login')}?next={detail_url(recipe)}" in html
    assert 'name="rating"' not in html


def test_detail_page_shows_empty_review_form_for_new_reviewer(client, user, recipe):
    client.force_login(user)
    html = client.get(detail_url(recipe)).content.decode()
    assert "Rate this recipe" in html and "Submit review" in html
    assert "Delete my review" not in html


def test_detail_page_prefills_existing_review(client, user, recipe):
    Review.objects.create(user=user, recipe=recipe, rating=4, comment="Pretty good")
    client.force_login(user)
    response = client.get(detail_url(recipe))
    html = response.content.decode()

    assert response.context["user_review"].rating == 4
    assert "Your review" in html and "Update review" in html and "Delete my review" in html
    assert re.search(r'value="4"[^>]*\bchecked\b', html)  # the 4-star radio is selected
    assert len(re.findall(r'name="rating"[^>]*\bchecked\b', html)) == 1  # and only that one
    assert "Pretty good</textarea>" in html
    assert '<span class="tag">you</span>' in html
