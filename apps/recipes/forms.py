"""Forms of the recipes app.

* Catalog and search forms validate query parameters. Invalid values (for
  example ``?max_time=abc``) are simply ignored instead of causing errors,
  and nothing unvalidated ever reaches a database query.
* The submission form validates recipes shared by users and converts them
  into the internal :class:`~apps.recipes.dto.RecipeData` format.
"""

from decimal import Decimal

from django import forms

from .adapters import parse_ingredient_line
from .dto import IngredientLine, RecipeData
from .models import Category, Recipe
from .services import CatalogFilters
from .video import youtube_video_id

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_INGREDIENT_LINES = 40
MAX_STEPS = 30

TIME_CHOICES = [
    ("", "Any time"),
    ("15", "Up to 15 min"),
    ("30", "Up to 30 min"),
    ("60", "Up to 1 hour"),
    ("120", "Up to 2 hours"),
]
RATING_CHOICES = [
    ("", "Any rating"),
    ("3", "3+ stars"),
    ("4", "4+ stars"),
    ("4.5", "4.5+ stars"),
]
SORT_CHOICES = [
    ("popular", "Most popular"),
    ("quickest", "Quickest"),
    ("newest", "Newest"),
    ("title", "Name (A-Z)"),
]


class CatalogFilterForm(forms.Form):
    category = forms.ChoiceField(required=False)
    max_time = forms.TypedChoiceField(
        choices=TIME_CHOICES, coerce=int, empty_value=None, required=False, label="Cooking time"
    )
    min_rating = forms.TypedChoiceField(
        choices=RATING_CHOICES, coerce=Decimal, empty_value=None, required=False, label="Rating"
    )
    sort = forms.ChoiceField(choices=SORT_CHOICES, required=False, label="Sort by")

    def __init__(self, *args, categories=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [("", "All categories")] + [
            (c.slug, c.name) for c in categories
        ]

    def to_filters(self) -> CatalogFilters:
        """Valid values become filters; invalid or missing ones are ignored."""
        if not self.is_bound:
            return CatalogFilters()
        self.is_valid()  # fills cleaned_data with every *valid* field
        data = self.cleaned_data
        return CatalogFilters(
            category=data.get("category") or None,
            max_time=data.get("max_time"),
            min_rating=data.get("min_rating"),
            sort=data.get("sort") or "popular",
        )


class RecipeSearchForm(forms.Form):
    q = forms.CharField(
        max_length=100,
        required=False,
        strip=True,
        label="Search recipes",
        widget=forms.TextInput(attrs={"placeholder": "Search recipes by name...", "type": "search"}),
    )

    def query(self) -> str:
        return self.cleaned_data.get("q", "") if self.is_valid() else ""


class RecipeSubmissionForm(forms.Form):
    """A recipe shared by a logged-in user.

    Ingredients are typed one per line in the same free-text form the CSV
    import understands ("200 g flour, sifted"), so the existing parser is
    reused. Category rules (e.g. soups need a cooking time) are applied
    afterwards by the category's Factory.
    """

    title = forms.CharField(max_length=150)
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), to_field_name="slug", empty_label="Choose a category"
    )
    description = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "What makes this dish special?"}),
    )
    prep_time = forms.IntegerField(min_value=0, max_value=1440, label="Preparation time (min)")
    cook_time = forms.IntegerField(min_value=0, max_value=1440, label="Cooking time (min)")
    servings = forms.IntegerField(min_value=1, max_value=100, initial=4)
    difficulty = forms.ChoiceField(choices=Recipe.Difficulty.choices, initial=Recipe.Difficulty.EASY)
    ingredients = forms.CharField(
        label="Ingredients",
        help_text="One per line: quantity, unit, name, then a note after a comma. "
                  "Write (optional) after garnishes. Example: 2 tbsp parsley, chopped (optional)",
        widget=forms.Textarea(attrs={
            "rows": 8,
            "placeholder": "300 g pasta\n2 eggs, beaten\n50 g parmesan, grated\nsalt\n1 tbsp parsley (optional)",
        }),
    )
    steps = forms.CharField(
        label="Instructions",
        help_text="One step per line.",
        widget=forms.Textarea(attrs={
            "rows": 7,
            "placeholder": "Cook the pasta in salted water.\nWhisk the eggs with the parmesan.\nToss everything together and serve.",
        }),
    )
    image = forms.ImageField(required=False, label="Photo", help_text="JPG, PNG or WebP, up to 5 MB.")
    video_url = forms.URLField(
        required=False, max_length=300, label="YouTube video",
        help_text="Optional link to a video tutorial on YouTube.",
        widget=forms.URLInput(attrs={"placeholder": "https://www.youtube.com/watch?v=..."}),
    )
    calories = forms.IntegerField(required=False, min_value=0, max_value=5000, label="Calories (kcal)")
    protein = forms.DecimalField(required=False, min_value=0, max_value=1000, max_digits=5,
                                 decimal_places=1, label="Protein (g)")
    fat = forms.DecimalField(required=False, min_value=0, max_value=1000, max_digits=5,
                             decimal_places=1, label="Fat (g)")
    carbs = forms.DecimalField(required=False, min_value=0, max_value=1000, max_digits=5,
                               decimal_places=1, label="Carbs (g)")

    def clean_ingredients(self) -> tuple[IngredientLine, ...]:
        # The field is required, so Django has already rejected an empty value.
        lines = [line.strip() for line in self.cleaned_data["ingredients"].splitlines() if line.strip()]
        if len(lines) > MAX_INGREDIENT_LINES:
            raise forms.ValidationError(f"Please list at most {MAX_INGREDIENT_LINES} ingredients.")
        parsed = []
        for number, line in enumerate(lines, start=1):
            try:
                parsed.append(parse_ingredient_line(line))
            except ValueError as exc:
                raise forms.ValidationError(
                    f"Line {number} (“{line}”) could not be read. Write it like “200 g flour”."
                ) from exc
        return tuple(parsed)

    def clean_steps(self) -> tuple[str, ...]:
        steps = tuple(line.strip() for line in self.cleaned_data["steps"].splitlines() if line.strip())
        if len(steps) > MAX_STEPS:
            raise forms.ValidationError(f"Please use at most {MAX_STEPS} steps.")
        if any(len(step) > 1000 for step in steps):
            raise forms.ValidationError("Each step can be at most 1000 characters long.")
        return steps

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and image.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("The photo is larger than 5 MB.")
        return image

    def clean_video_url(self) -> str:
        url = self.cleaned_data.get("video_url", "")
        if url and youtube_video_id(url) is None:
            raise forms.ValidationError("Please paste a link to a YouTube video.")
        return url

    def to_recipe_data(self) -> RecipeData:
        """The validated form in the internal format used by the factories."""
        data = self.cleaned_data
        return RecipeData(
            title=data["title"].strip(),
            category_slug=data["category"].slug,
            description=data["description"].strip(),
            prep_time_minutes=data["prep_time"],
            cook_time_minutes=data["cook_time"],
            servings=data["servings"],
            difficulty=data["difficulty"],
            ingredients=data["ingredients"],
            steps=data["steps"],
            video_url=data.get("video_url", ""),
            calories=data.get("calories"),
            protein_grams=data.get("protein"),
            fat_grams=data.get("fat"),
            carbs_grams=data.get("carbs"),
        )
