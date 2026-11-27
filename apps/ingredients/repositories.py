"""Data access for ingredients."""

from collections.abc import Iterable

from django.db import models

from apps.core.repositories import BaseRepository

from .models import Ingredient


class IngredientRepository(BaseRepository):
    model = Ingredient

    def get_by_name(self, name: str) -> Ingredient | None:
        return self.get_queryset().filter(name=Ingredient.normalize_name(name)).first()

    def get_or_create(self, name: str, is_staple: bool = False) -> tuple[Ingredient, bool]:
        """Find an ingredient by its normalized name or create it."""
        return self.model.objects.get_or_create(
            name=Ingredient.normalize_name(name),
            defaults={"is_staple": is_staple},
        )

    def find_by_names(self, names: Iterable[str]) -> models.QuerySet:
        """Ingredients whose normalized name is in ``names`` (unknown names are ignored)."""
        normalized = {Ingredient.normalize_name(n) for n in names if str(n).strip()}
        return self.get_queryset().filter(name__in=normalized)

    def search_by_prefix(self, prefix: str, limit: int = 10) -> models.QuerySet:
        """Autocomplete suggestions: names where any word starts with ``prefix``.

        "tom" -> "tomato", "tomato paste"; "pep" -> "bell pepper", "black pepper".
        """
        prefix = Ingredient.normalize_name(prefix)
        if not prefix:
            return self.get_queryset().none()
        return self.get_queryset().filter(
            models.Q(name__startswith=prefix) | models.Q(name__contains=f" {prefix}")
        )[:limit]

    def list_staples(self) -> models.QuerySet:
        return self.get_queryset().filter(is_staple=True)

    def mark_as_staples(self, names: Iterable[str]) -> int:
        """Flag the given ingredients as pantry staples. Returns rows updated."""
        return self.find_by_names(names).filter(is_staple=False).update(is_staple=True)
