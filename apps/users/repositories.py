"""Data access for users' favorite recipes."""

from django.db import models

from apps.core.repositories import BaseRepository
from apps.recipes.models import Recipe

from .models import Favorite


class FavoriteRepository(BaseRepository):
    model = Favorite

    def add(self, user, recipe) -> tuple[Favorite, bool]:
        """Save a recipe to favorites. Adding twice is harmless (returns created=False)."""
        return self.model.objects.get_or_create(user=user, recipe=recipe)

    def remove(self, user, recipe) -> bool:
        """Remove a recipe from favorites. Returns True if something was deleted."""
        deleted, _ = self.model.objects.filter(user=user, recipe=recipe).delete()
        return deleted > 0

    def is_favorite(self, user, recipe) -> bool:
        return self.model.objects.filter(user=user, recipe=recipe).exists()

    def list_recipes_for_user(self, user) -> models.QuerySet:
        """The user's favorite recipes, most recently saved first."""
        return (
            Recipe.objects.select_related("category")
            .filter(favorites__user=user)
            .order_by("-favorites__created_at")
        )

    def favorite_recipe_ids(self, user) -> set[int]:
        """IDs of all favorite recipes, used to mark cards as saved in lists."""
        return set(self.model.objects.filter(user=user).values_list("recipe_id", flat=True))
