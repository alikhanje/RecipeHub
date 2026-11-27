"""Favorites: service rules and HTTP views (form post and JSON)."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.users.models import Favorite
from apps.users.services import FavoriteService

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

FAVORITES = reverse("users:favorites")


@pytest.fixture
def recipe(make_recipe):
    return make_recipe("Tomato Soup")


def toggle_url(recipe):
    return reverse("users:favorite_toggle", args=[recipe.slug])


# --- Service ----------------------------------------------------------------------

def test_service_toggle_adds_then_removes(user, recipe):
    service = FavoriteService()
    assert service.toggle(user, recipe) is True
    assert service.is_favorite(user, recipe)
    assert service.toggle(user, recipe) is False
    assert not service.is_favorite(user, recipe)


def test_service_rejects_anonymous_users(recipe):
    service = FavoriteService()
    assert service.is_favorite(AnonymousUser(), recipe) is False
    with pytest.raises(PermissionDenied):
        service.toggle(AnonymousUser(), recipe)
    with pytest.raises(PermissionDenied):
        service.list_recipes(AnonymousUser())


# --- Views ------------------------------------------------------------------------------

def test_toggle_via_form_post_redirects_back_with_message(client, user, recipe):
    client.force_login(user)

    response = client.post(toggle_url(recipe), follow=True)
    assert Favorite.objects.filter(user=user, recipe=recipe).exists()
    assert b"Tomato Soup saved to your favorites." in response.content
    assert response.redirect_chain[-1][0] == reverse("recipes:detail", args=[recipe.slug])

    client.post(toggle_url(recipe))
    assert not Favorite.objects.exists()


def test_toggle_via_fetch_returns_json(client, user, recipe):
    client.force_login(user)
    headers = {"Accept": "application/json"}

    assert client.post(toggle_url(recipe), headers=headers).json() == {"is_favorite": True}
    assert client.post(toggle_url(recipe), headers=headers).json() == {"is_favorite": False}


def test_anonymous_toggle_requires_login(client, recipe):
    redirect = client.post(toggle_url(recipe))
    assert redirect.url.startswith(reverse("users:login"))

    json_response = client.post(toggle_url(recipe), headers={"Accept": "application/json"})
    assert json_response.status_code == 401
    assert json_response.json()["error"] == "login_required"
    assert not Favorite.objects.exists()


def test_toggle_requires_post_and_existing_recipe(client, user, recipe):
    client.force_login(user)
    assert client.get(toggle_url(recipe)).status_code == 405
    assert client.post(reverse("users:favorite_toggle", args=["nope"])).status_code == 404


def test_toggle_ignores_external_next(client, user, recipe):
    client.force_login(user)
    response = client.post(toggle_url(recipe), {"next": "https://evil.example/"})
    assert response.url == reverse("recipes:detail", args=[recipe.slug])


def test_favorites_page_lists_only_own_recipes(client, make_user, make_recipe):
    me, other = make_user("me"), make_user("other")
    soup, salad, cake = make_recipe("Soup"), make_recipe("Salad"), make_recipe("Cake")
    Favorite.objects.create(user=me, recipe=soup)
    Favorite.objects.create(user=me, recipe=salad)
    Favorite.objects.create(user=other, recipe=cake)

    client.force_login(me)
    response = client.get(FAVORITES)

    assert [r.title for r in response.context["recipes"]] == ["Salad", "Soup"]  # newest first
    assert b"Cake" not in response.content


def test_favorites_page_empty_state(client, user):
    client.force_login(user)
    assert b"You haven't saved any recipes yet." in client.get(FAVORITES).content


def test_favorites_page_requires_login(client):
    response = client.get(FAVORITES)
    assert response.status_code == 302
    assert response.url == f"{reverse('users:login')}?next={FAVORITES}"


def test_detail_page_shows_favorite_state(client, user, recipe):
    client.force_login(user)
    assert b"Save to favorites" in client.get(reverse("recipes:detail", args=[recipe.slug])).content

    Favorite.objects.create(user=user, recipe=recipe)
    html = client.get(reverse("recipes:detail", args=[recipe.slug])).content.decode()
    assert "Saved to favorites" in html and 'aria-pressed="true"' in html
