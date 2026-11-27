"""User and favorites models for RecipeHub.

A custom user model is defined from the start of the project (Django's
official recommendation) so that profile fields can be added later without a
risky migration away from ``auth.User``.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Site user. Extends Django's built-in user with a unique e-mail."""

    email = models.EmailField("email address", unique=True)

    # Many-to-many User <-> Recipe through the explicit Favorite table,
    # which also records when the recipe was saved.
    favorite_recipes = models.ManyToManyField(
        "recipes.Recipe",
        through="Favorite",
        related_name="favorited_by",
        blank=True,
    )

    class Meta:
        ordering = ["username"]

    def __str__(self) -> str:
        return self.username


class Favorite(models.Model):
    """A recipe saved by a user. One row per (user, recipe) pair."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorites")
    recipe = models.ForeignKey(
        "recipes.Recipe", on_delete=models.CASCADE, related_name="favorites"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "recipe"], name="unique_favorite_per_user"),
        ]

    def __str__(self) -> str:
        return f"{self.user} * {self.recipe}"
