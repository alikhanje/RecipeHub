"""User registration, login and logout through the real HTTP views."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

SIGNUP = reverse("users:signup")
LOGIN = reverse("users:login")
LOGOUT = reverse("users:logout")
STRONG = "Tasty-Recipes-2026"


def signup_data(**overrides):
    data = {"username": "chef", "email": "Chef@Example.com", "password1": STRONG, "password2": STRONG}
    data.update(overrides)
    return data


def is_logged_in(client) -> bool:
    return "_auth_user_id" in client.session


# --- Registration ---------------------------------------------------------------

def test_signup_page_renders(client):
    response = client.get(SIGNUP)
    assert response.status_code == 200
    assert b"Create your account" in response.content


def test_signup_creates_user_and_logs_in(client):
    response = client.post(SIGNUP, signup_data(), follow=True)

    user = get_user_model().objects.get(username="chef")
    assert user.email == "chef@example.com"  # normalized
    assert user.check_password(STRONG)  # stored hashed, not in plain text
    assert user.password != STRONG
    assert is_logged_in(client)
    assert b"Welcome to RecipeHub, chef!" in response.content


def test_signup_rejects_duplicate_email_case_insensitively(client, make_user):
    make_user("existing")  # existing@example.com
    response = client.post(SIGNUP, signup_data(email="EXISTING@example.com"))

    assert response.status_code == 200
    assert b"An account with this e-mail already exists." in response.content
    assert not get_user_model().objects.filter(username="chef").exists()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"password1": "12345678", "password2": "12345678"}, b"too common"),
        ({"password2": "different-Pass-1"}, b"didn"),  # "The two password fields didn't match"
        ({"username": ""}, b"This field is required"),
        ({"email": "not-an-email"}, b"valid email"),
    ],
)
def test_signup_validation_errors(client, overrides, message):
    response = client.post(SIGNUP, signup_data(**overrides))
    assert response.status_code == 200
    assert message in response.content
    assert not is_logged_in(client)


def test_signup_redirects_to_safe_next_only(client):
    ok = client.post(SIGNUP + "?next=/recipes/", {**signup_data(), "next": "/recipes/"})
    assert ok.url == "/recipes/"

    client.post(LOGOUT)
    evil = client.post(SIGNUP, {**signup_data(username="chef2", email="c2@example.com"),
                                "next": "https://evil.example/phish"})
    assert evil.url == reverse("core:home")


def test_logged_in_user_is_redirected_away_from_signup(client, user):
    client.force_login(user)
    assert client.get(SIGNUP).url == reverse("core:home")


# --- Login / logout -----------------------------------------------------------------

def test_login_with_valid_credentials(client, user):
    response = client.post(LOGIN, {"username": "alice", "password": "S3cure-pass!"}, follow=True)
    assert is_logged_in(client)
    assert b"Welcome back, alice!" in response.content


def test_login_with_wrong_password_fails(client, user):
    response = client.post(LOGIN, {"username": "alice", "password": "wrong"})
    assert response.status_code == 200
    assert b"Please enter a correct username and password" in response.content
    assert not is_logged_in(client)


def test_login_follows_safe_next_and_ignores_external(client, user):
    ok = client.post(LOGIN, {"username": "alice", "password": "S3cure-pass!", "next": "/recipes/"})
    assert ok.url == "/recipes/"

    client.post(LOGOUT)
    evil = client.post(LOGIN, {"username": "alice", "password": "S3cure-pass!",
                               "next": "https://evil.example/"})
    assert "evil.example" not in evil.url


def test_logout_requires_post(client, user):
    client.force_login(user)
    assert client.get(LOGOUT).status_code == 405
    assert is_logged_in(client)

    client.post(LOGOUT)
    assert not is_logged_in(client)


def test_header_reflects_login_state(client, user):
    anonymous = client.get(reverse("core:home")).content.decode()
    assert "Log in" in anonymous and "Sign up" in anonymous and "Favorites" not in anonymous

    client.force_login(user)
    logged_in = client.get(reverse("core:home")).content.decode()
    assert "Log out" in logged_in and "alice" in logged_in and "Favorites" in logged_in


def test_login_form_is_csrf_protected(user):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    response = strict.post(LOGIN, {"username": "alice", "password": "S3cure-pass!"})
    assert response.status_code == 403
