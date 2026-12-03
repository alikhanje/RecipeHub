"""Form for the "What can I cook?" ingredient search."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.config import get_config

from .strategies import available_strategies


class IngredientSearchForm(forms.Form):
    ingredients = forms.CharField(
        max_length=500,
        required=False,
        label=_("Your ingredients"),
        help_text=_("Separate ingredients with commas, e.g. eggs, milk, flour."),
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "eggs, milk, flour, butter"}),
    )
    # A plain text field: an unknown key is not an error, it simply falls back
    # to the configured default strategy (see get_strategy).
    strategy = forms.CharField(required=False, max_length=30, label=_("Matching"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The radio buttons are rendered from the strategy registry, so a newly
        # registered strategy appears in the form automatically.
        self.strategies = available_strategies()
        self.fields["strategy"].initial = get_config().default_match_strategy

    def selected_strategy_key(self) -> str | None:
        return self.cleaned_data.get("strategy") or None
