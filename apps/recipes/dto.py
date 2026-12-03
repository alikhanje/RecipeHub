"""Internal data structures for recipe data that is not yet in the database.

``RecipeData`` is the application's own, format-independent description of a
recipe. Import adapters translate external formats (JSON, CSV) *into* it, and
recipe factories build database objects *from* it. Neither side needs to know
about the other.
"""

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class IngredientLine:
    """One ingredient of a recipe: "200 g flour, sifted"."""

    name: str
    quantity: Decimal | None = None  # None = "to taste"
    unit: str = ""
    note: str = ""
    is_optional: bool = False


@dataclass(frozen=True)
class RecipeData:
    """A complete recipe in the internal format."""

    title: str
    category_slug: str
    description: str
    prep_time_minutes: int = 0
    cook_time_minutes: int = 0
    servings: int | None = None  # None = use the category factory's default
    difficulty: str | None = None  # None = use the category factory's default
    ingredients: tuple[IngredientLine, ...] = field(default_factory=tuple)
    steps: tuple[str, ...] = field(default_factory=tuple)
    image_url: str = ""  # external photo (http/https), optional
    video_url: str = ""  # YouTube tutorial, optional
    # Approximate nutrition per serving; None = unknown.
    calories: int | None = None
    protein_grams: Decimal | None = None
    fat_grams: Decimal | None = None
    carbs_grams: Decimal | None = None
