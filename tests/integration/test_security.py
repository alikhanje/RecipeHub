"""Security-related behaviour of the whole site (headers, policy, access rules)."""

import re
import runpy
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

TEMPLATE_DIRS = [Path(settings.BASE_DIR) / "templates", Path(settings.BASE_DIR) / "apps"]


def test_content_security_policy_header(client):
    csp = client.get(reverse("core:home"))["Content-Security-Policy"]

    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp
    assert "img-src 'self' https://images.unsplash.com data:" in csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp


def test_templates_have_no_inline_scripts_styles_or_handlers():
    """Everything the CSP would block must be absent from our own templates."""
    offenders = []
    for folder in TEMPLATE_DIRS:
        for path in folder.rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            if re.search(r'\sstyle="', text) or re.search(r"\son[a-z]+=\"", text):
                offenders.append(str(path))
            if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text):
                offenders.append(str(path))
    assert offenders == []


@pytest.mark.parametrize(
    "header, value",
    [
        ("X-Frame-Options", "DENY"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "same-origin"),
        ("Cross-Origin-Opener-Policy", "same-origin"),
    ],
)
def test_security_headers(client, header, value):
    assert client.get(reverse("recipes:catalog"))[header] == value


def test_session_cookie_is_http_only(client, user):
    response = client.post(reverse("users:login"), {"username": "alice", "password": "S3cure-pass!"})
    assert response.cookies[settings.SESSION_COOKIE_NAME]["httponly"]


@pytest.mark.parametrize(
    "url_name, args",
    [
        ("users:favorites", []),
    ],
)
def test_private_pages_require_login(client, url_name, args):
    response = client.get(reverse(url_name, args=args))
    assert response.status_code == 302
    assert response.url.startswith(reverse("users:login"))


def test_state_changing_endpoints_reject_get(client, user, make_recipe):
    recipe = make_recipe()
    client.force_login(user)
    for name in ("reviews:submit", "reviews:delete", "users:favorite_toggle"):
        assert client.get(reverse(name, args=[recipe.slug])).status_code == 405, name
    assert client.get(reverse("users:logout")).status_code == 405


def test_admin_requires_staff(client, user):
    client.force_login(user)  # ordinary user
    response = client.get("/admin/")
    assert response.status_code == 302
    assert "/admin/login/" in response.url


def test_production_settings_refuse_to_start_without_secret_key(monkeypatch):
    """settings.py raises ImproperlyConfigured when DEBUG is off and no key is set.

    The settings file is executed in isolation (runpy), so the settings of the
    running test session are not affected. Existing environment variables win
    over .env, so the empty key below is what settings.py sees.
    """
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "")
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY must be set"):
        runpy.run_path(str(Path(settings.BASE_DIR) / "config" / "settings.py"))


def test_production_settings_enable_https_protections(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 60 + "-test-only-random-value-0123456789")
    prod = runpy.run_path(str(Path(settings.BASE_DIR) / "config" / "settings.py"))

    assert prod["DEBUG"] is False
    assert prod["SESSION_COOKIE_SECURE"] and prod["CSRF_COOKIE_SECURE"]
    assert prod["SECURE_SSL_REDIRECT"] is True
    assert prod["SECURE_HSTS_SECONDS"] > 0
