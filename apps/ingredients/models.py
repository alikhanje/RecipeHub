"""Database models for the ingredients app."""

from django.db import models


class Ingredient(models.Model):
    """A single ingredient in the shared dictionary (e.g. "tomato").

    Names are stored in a normalized form (trimmed, single spaces, lower case)
    so that "Tomato", " tomato " and "TOMATO" are the same ingredient. This is
    what makes ingredient-based search reliable.
    """

    name = models.CharField(max_length=80, unique=True)
    is_staple = models.BooleanField(
        default=False,
        help_text=(
            "Basic pantry item (salt, black pepper, water) that the "
            "recommendation engine may assume every user already has."
        ),
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(name=""),
                name="ingredient_name_not_empty",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @staticmethod
    def normalize_name(raw_name: str) -> str:
        """Canonical form of an ingredient name: "  Black  Pepper " -> "black pepper"."""
        return " ".join(str(raw_name).split()).lower()

    def clean(self) -> None:
        # Normalize before form validation, so the unique check compares
        # canonical names.
        self.name = self.normalize_name(self.name)

    def save(self, *args, **kwargs) -> None:
        self.name = self.normalize_name(self.name)
        super().save(*args, **kwargs)
