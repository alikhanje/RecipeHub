"""Business logic for users' favorite recipes."""

from django.core.exceptions import PermissionDenied

from .repositories import FavoriteRepository


class FavoriteService:
    """Add, remove and list favorites. Only logged-in users have favorites."""

    def __init__(self, favorite_repository: FavoriteRepository | None = None) -> None:
        self.favorites = favorite_repository or FavoriteRepository()

    def toggle(self, user, recipe) -> bool:
        """Save the recipe if it isn't saved yet, otherwise remove it.

        Returns the new state: ``True`` = now a favorite.
        """
        self._require_login(user)
        if self.favorites.remove(user, recipe):
            return False
        self.favorites.add(user, recipe)
        return True

    def is_favorite(self, user, recipe) -> bool:
        if not getattr(user, "is_authenticated", False):
            return False
        return self.favorites.is_favorite(user, recipe)

    def list_recipes(self, user):
        self._require_login(user)
        return self.favorites.list_recipes_for_user(user)

    @staticmethod
    def _require_login(user) -> None:
        if not getattr(user, "is_authenticated", False):
            raise PermissionDenied("You must be logged in to save favorites.")
