"""Forms that validate the recipe catalog and search query parameters.

Every value from the URL goes through a form first. Invalid values (for
example ``?max_time=abc``) are simply ignored instead of causing errors, and
nothing unvalidated ever reaches a database query.
"""

from decimal import Decimal

from django import forms

from .services import CatalogFilters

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
