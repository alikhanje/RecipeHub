"""Data access for reviews."""

from django.db import models

from apps.core.repositories import BaseRepository

from .models import Review


class ReviewRepository(BaseRepository):
    model = Review

    def get_queryset(self) -> models.QuerySet:
        return super().get_queryset().select_related("user", "recipe")

    def get_for(self, user, recipe) -> Review | None:
        """The user's review of this recipe, if any."""
        return self.get_queryset().filter(user=user, recipe=recipe).first()

    def save_review(self, user, recipe, rating: int, comment: str = "") -> tuple[Review, bool]:
        """Create the user's review or update the existing one.

        Returns ``(review, created)``. Because of the (user, recipe) unique
        constraint a user can never have two reviews of one recipe.
        """
        return self.model.objects.update_or_create(
            user=user,
            recipe=recipe,
            defaults={"rating": rating, "comment": comment},
        )

    def delete_for(self, user, recipe) -> bool:
        """Delete the user's review of ``recipe``. Returns True if one existed."""
        deleted, _ = self.model.objects.filter(user=user, recipe=recipe).delete()
        return deleted > 0

    def list_for_recipe(self, recipe) -> models.QuerySet:
        return self.get_queryset().filter(recipe=recipe)
