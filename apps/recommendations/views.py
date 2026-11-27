"""View of the ingredient-based recipe search ("What can I cook?")."""

from django.shortcuts import render

from apps.core.config import get_config
from apps.ingredients.repositories import IngredientRepository

from .forms import IngredientSearchForm
from .services import RecommendationService
from .strategies import get_strategy


def ingredient_search(request):
    form = IngredientSearchForm(request.GET or None)
    result = None
    if form.is_bound and form.is_valid() and form.cleaned_data["ingredients"].strip():
        strategy = get_strategy(form.selected_strategy_key())
        result = RecommendationService(strategy).recommend(form.cleaned_data["ingredients"])

    config = get_config()
    staples = (
        list(IngredientRepository().list_staples().values_list("name", flat=True))
        if config.assume_staples_available
        else []
    )
    return render(
        request,
        "recommendations/ingredient_search.html",
        {"form": form, "result": result, "staples": staples},
    )
