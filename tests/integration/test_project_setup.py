"""Stage 1 smoke tests: the project is wired correctly."""

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = pytest.mark.integration

PROJECT_APPS = ["core", "users", "ingredients", "recipes", "reviews", "recommendations"]


@pytest.mark.parametrize("label", PROJECT_APPS)
def test_project_app_is_installed(label):
    assert apps.is_installed(f"apps.{label}")
    assert apps.get_app_config(label).name == f"apps.{label}"


def test_custom_user_model_is_active():
    assert get_user_model()._meta.label == "users.User"


@pytest.mark.django_db
def test_user_email_must_be_unique():
    from django.db import IntegrityError

    user_model = get_user_model()
    user_model.objects.create_user("alice", "alice@example.com", "S3cure-pass!")
    with pytest.raises(IntegrityError):
        user_model.objects.create_user("bob", "alice@example.com", "S3cure-pass!")


@pytest.mark.django_db
def test_home_page_renders_base_layout(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    templates = [t.name for t in response.templates]
    assert "core/home.html" in templates
    assert "base.html" in templates
    assert b"RecipeHub" in response.content


@pytest.mark.django_db
def test_security_headers_present(client):
    response = client.get(reverse("core:home"))

    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"
