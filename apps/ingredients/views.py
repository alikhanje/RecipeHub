"""JSON endpoint for ingredient autocomplete (used by the ingredient chips input)."""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .repositories import IngredientRepository

MAX_QUERY_LENGTH = 50


@require_GET
def suggest(request):
    """``/ingredients/suggest/?q=tom`` -> ``{"results": ["tomato", "tomato paste"]}``"""
    query = request.GET.get("q", "")[:MAX_QUERY_LENGTH]
    names = IngredientRepository().search_by_prefix(query).values_list("name", flat=True)
    return JsonResponse({"results": list(names)})
