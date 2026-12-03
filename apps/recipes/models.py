"""Database models for the recipes app.

Relationships:
    Category   1 ──< Recipe             (one-to-many)
    Recipe     1 ──< RecipeStep         (one-to-many)
    Recipe     >──< Ingredient          (many-to-many through RecipeIngredient,
                                         which also stores quantity and unit)
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.utils.text import slugify
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.utils import unique_slugify

from .video import embed_url, youtube_video_id

#: Category slugs that have their own placeholder picture in static/img/placeholders/.
PLACEHOLDER_CATEGORIES = frozenset(
    {"main-courses", "soups", "salads", "appetizers", "desserts", "breakfast"}
)


def category_placeholder(category_slug: str) -> str:
    """Static URL of the placeholder picture for a category (generic if unknown)."""
    name = category_slug if category_slug in PLACEHOLDER_CATEGORIES else "recipe"
    return static(f"img/placeholders/{name}.svg")


class Category(models.Model):
    """Recipe category shown in the catalog (Soups, Desserts, ...)."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    description = models.CharField(max_length=255, blank=True)
    image = models.ImageField(upload_to="categories/", blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name

    @property
    def display_name(self) -> str:
        """Name in the active language (the six fixed categories are translated)."""
        return gettext(self.name)

    @property
    def display_description(self) -> str:
        return gettext(self.description) if self.description else ""

    @property
    def placeholder_src(self) -> str:
        return category_placeholder(self.slug)

    @property
    def cover_src(self) -> str:
        """Uploaded image, else the top recipe's photo (``cover_url`` annotation), else placeholder."""
        if self.image:
            return self.image.url
        return getattr(self, "cover_url", None) or self.placeholder_src


class Recipe(models.Model):
    """A recipe with its metadata.

    ``average_rating`` and ``rating_count`` are denormalized copies of the
    review statistics. They are recalculated whenever a review is created,
    changed or deleted (RatingRecalculationObserver, see apps/reviews/), so
    sorting by popularity is a cheap indexed query
    instead of an aggregate over all reviews on every page load.
    """

    class Difficulty(models.TextChoices):
        EASY = "easy", _("Easy")
        MEDIUM = "medium", _("Medium")
        HARD = "hard", _("Hard")

    title = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    description = models.TextField()
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,  # a category with recipes cannot be deleted
        related_name="recipes",
    )
    image = models.ImageField(upload_to="recipes/", blank=True)
    image_url = models.URLField(
        max_length=500,
        blank=True,
        help_text="External photo URL, used when no image file is uploaded.",
    )
    prep_time_minutes = models.PositiveSmallIntegerField(default=0)
    cook_time_minutes = models.PositiveSmallIntegerField(default=0)
    servings = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    difficulty = models.CharField(
        max_length=10, choices=Difficulty.choices, default=Difficulty.EASY
    )
    ingredients = models.ManyToManyField(
        "ingredients.Ingredient",
        through="RecipeIngredient",
        related_name="recipes",
    )
    average_rating = models.DecimalField(
        max_digits=3, decimal_places=2, default=Decimal("0.00")
    )
    rating_count = models.PositiveIntegerField(default=0)

    # Approximate nutrition per serving (empty = unknown).
    calories = models.PositiveSmallIntegerField(null=True, blank=True, help_text="kcal per serving")
    protein_grams = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    fat_grams = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    carbs_grams = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)

    video_url = models.URLField(
        max_length=300, blank=True, help_text="YouTube video tutorial (watch URL)."
    )
    # The user who submitted the recipe; empty for sample / imported recipes.
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,  # keep the recipe if the account is deleted
        null=True,
        blank=True,
        related_name="submitted_recipes",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        indexes = [
            models.Index(fields=["-average_rating", "-rating_count"], name="recipe_popularity_idx"),
            models.Index(fields=["title"], name="recipe_title_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(average_rating__gte=0) & models.Q(average_rating__lte=5),
                name="recipe_average_rating_range",
            ),
            models.CheckConstraint(
                condition=models.Q(prep_time_minutes__gt=0) | models.Q(cook_time_minutes__gt=0),
                name="recipe_total_time_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(servings__gte=1),
                name="recipe_servings_positive",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(protein_grams__isnull=True) | models.Q(protein_grams__gte=0))
                    & (models.Q(fat_grams__isnull=True) | models.Q(fat_grams__gte=0))
                    & (models.Q(carbs_grams__isnull=True) | models.Q(carbs_grams__gte=0))
                ),
                name="recipe_macros_not_negative",
            ),
        ]

    #: Slugs that would clash with fixed URLs under /recipes/.
    RESERVED_SLUGS = frozenset({"new", "mine", "search"})

    def __str__(self) -> str:
        return self.title

    @property
    def has_nutrition(self) -> bool:
        return self.calories is not None

    @property
    def youtube_video_id(self) -> str | None:
        return youtube_video_id(self.video_url)

    @property
    def video_embed_url(self) -> str:
        video_id = self.youtube_video_id
        return embed_url(video_id) if video_id else ""

    @property
    def total_time_minutes(self) -> int:
        return self.prep_time_minutes + self.cook_time_minutes

    @property
    def image_src(self) -> str:
        """The picture to show: uploaded file, else external URL, else category placeholder."""
        if self.image:
            return self.image.url
        if self.image_url:
            return self.image_url
        return self.placeholder_src

    @property
    def placeholder_src(self) -> str:
        """Local picture shown if there is no photo or the photo fails to load."""
        return category_placeholder(self.category.slug if self.category_id else "")

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            title = self.title
            if slugify(title) in self.RESERVED_SLUGS:
                title = f"{title} recipe"  # "New" -> "new-recipe", not the /recipes/new/ page
            self.slug = unique_slugify(self, title)
        super().save(*args, **kwargs)


class RecipeIngredient(models.Model):
    """Association table between Recipe and Ingredient, plus the amount."""

    class Unit(models.TextChoices):
        NONE = "", pgettext_lazy("unit", "(none)")
        GRAM = "g", pgettext_lazy("unit", "g")
        KILOGRAM = "kg", pgettext_lazy("unit", "kg")
        MILLILITER = "ml", pgettext_lazy("unit", "ml")
        LITER = "l", pgettext_lazy("unit", "l")
        TEASPOON = "tsp", pgettext_lazy("unit", "tsp")
        TABLESPOON = "tbsp", pgettext_lazy("unit", "tbsp")
        CUP = "cup", pgettext_lazy("unit", "cup")
        PIECE = "pcs", pgettext_lazy("unit", "pcs")
        CLOVE = "clove", pgettext_lazy("unit", "clove")
        SLICE = "slice", pgettext_lazy("unit", "slice")
        PINCH = "pinch", pgettext_lazy("unit", "pinch")
        HANDFUL = "handful", pgettext_lazy("unit", "handful")

    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name="recipe_ingredients"
    )
    ingredient = models.ForeignKey(
        "ingredients.Ingredient",
        on_delete=models.PROTECT,  # keep the dictionary consistent
        related_name="recipe_links",
    )
    # NULL quantity means "to taste" (e.g. salt).
    quantity = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=10, choices=Unit.choices, blank=True, default=Unit.NONE)
    note = models.CharField(max_length=100, blank=True, help_text='e.g. "finely chopped"')
    is_optional = models.BooleanField(
        default=False,
        help_text="Optional ingredients are never reported as missing.",
    )
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipe", "ingredient"], name="unique_ingredient_per_recipe"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__isnull=True) | models.Q(quantity__gt=0),
                name="recipe_ingredient_quantity_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantity_display} {self.ingredient}"

    @property
    def quantity_display(self) -> str:
        """Human-friendly amount: Decimal("2.00") + "g" -> "2 g"; None -> "to taste".

        The unit is shown in the active language ("2 g" / "2 г").
        """
        if self.quantity is None:
            return gettext("to taste")
        # normalize() drops trailing zeros: 2.00 -> 2, 0.50 -> 0.5
        amount = format(self.quantity.normalize(), "f")
        unit = self.get_unit_display() if self.unit else ""
        return f"{amount} {unit}".strip()


class RecipeStep(models.Model):
    """One numbered step of the cooking instructions."""

    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    instruction = models.TextField()

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(fields=["recipe", "order"], name="unique_step_order_per_recipe"),
            models.CheckConstraint(condition=models.Q(order__gte=1), name="recipe_step_order_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.recipe} - step {self.order}"
