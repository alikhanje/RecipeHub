"""Brute-force protection on the login form."""

import pytest
from django.core.cache import cache
from django.urls import reverse

from apps.users.throttling import LoginThrottle

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

LOGIN = reverse("users:login")
GOOD = {"username": "alice", "password": "S3cure-pass!"}
BAD = {"username": "alice", "password": "wrong"}


def logged_in(client) -> bool:
    return "_auth_user_id" in client.session


def fail(client, times, ip="10.0.0.1", data=BAD):
    for _ in range(times):
        client.post(LOGIN, data, REMOTE_ADDR=ip)


def test_lockout_after_max_failures_even_with_correct_password(client, user, recipehub_settings):
    recipehub_settings(login_max_attempts=3, login_lockout_seconds=600)
    fail(client, 3)

    response = client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1")

    assert response.status_code == 429
    assert b"Too many failed login attempts" in response.content
    assert b"wait 10 minutes" in response.content
    assert not logged_in(client)


def test_failures_below_the_limit_do_not_block(client, user, recipehub_settings):
    recipehub_settings(login_max_attempts=3)
    fail(client, 2)
    client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1")
    assert logged_in(client)


def test_successful_login_resets_the_counter(client, user, recipehub_settings):
    recipehub_settings(login_max_attempts=3)
    fail(client, 2)
    client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1")
    client.post(reverse("users:logout"))

    fail(client, 2)  # would be 4 in total without the reset
    client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1")
    assert logged_in(client)


def test_lock_is_per_ip_and_username(client, user, make_user, recipehub_settings):
    recipehub_settings(login_max_attempts=2)
    make_user("bob")
    fail(client, 2, ip="10.0.0.1")  # alice locked from 10.0.0.1 only

    client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.2")  # same user, other address
    assert logged_in(client)
    client.post(reverse("users:logout"))

    client.post(LOGIN, {"username": "bob", "password": "S3cure-pass!"}, REMOTE_ADDR="10.0.0.1")
    assert logged_in(client)  # other user, same address


def test_username_case_does_not_bypass_the_lock(client, user, recipehub_settings):
    recipehub_settings(login_max_attempts=2)
    fail(client, 1, data={"username": "alice", "password": "x"})
    fail(client, 1, data={"username": "ALICE", "password": "x"})
    assert client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1").status_code == 429


def test_lock_expires(client, user, recipehub_settings):
    recipehub_settings(login_max_attempts=1)
    fail(client, 1)
    assert client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1").status_code == 429

    cache.delete(LoginThrottle("10.0.0.1", "alice").key)  # simulate the timeout passing
    client.post(LOGIN, GOOD, REMOTE_ADDR="10.0.0.1")
    assert logged_in(client)


def test_cache_key_does_not_contain_the_username():
    key = LoginThrottle("10.0.0.1", "alice").key
    assert "alice" not in key and key.startswith("login-fail:")
