"""Views of the core app.

Views stay thin: they only collect request data, call services and render
templates. Business logic lives in the apps' service modules.
"""

from django.shortcuts import render
from django.utils.translation import gettext_lazy as _

from apps.recipes.services import RecipeQueryService

#: Ready-made ingredient combinations offered on the home page. Each one
#: matches at least one sample recipe completely.
QUICK_INGREDIENT_SETS = [
    {"label": _("Breakfast basics"), "ingredients": "eggs, milk, butter, flour"},
    {"label": _("Italian salad"), "ingredients": "tomato, mozzarella, basil, olive oil"},
    {"label": _("Pasta pantry"), "ingredients": "pasta, chicken breast, garlic, heavy cream, parmesan, butter, olive oil"},
    {"label": _("Avocado lover"), "ingredients": "avocado, lime, red onion, tomato"},
]


def home(request):
    """Home page: hero with ingredient search, popular recipes and categories."""
    service = RecipeQueryService()
    popular = service.get_popular_recipes()
    return render(
        request,
        "core/home.html",
        {
            "popular_recipes": popular,
            "hero_recipes": popular[:3],
            "categories": service.list_categories_with_covers(),
            "quick_sets": QUICK_INGREDIENT_SETS,
        },
    )


def page_not_found(request, exception):
    """Custom 404 page in the site's design."""
    return render(request, "404.html", status=404)
