"""Views of the recipes app: catalog, search and recipe details.

Views stay thin: validate input with a form, call RecipeQueryService, render
a template. They contain no query or business logic of their own.
"""

from django.http import Http404
from django.shortcuts import render

from apps.reviews.forms import ReviewForm
from apps.reviews.services import ReviewService
from apps.users.services import FavoriteService

from .forms import CatalogFilterForm, RecipeSearchForm
from .services import RecipeQueryService


def catalog(request):
    """Recipe catalog filtered by category, cooking time and rating."""
    service = RecipeQueryService()
    categories = service.list_categories()
    form = CatalogFilterForm(request.GET or None, categories=categories)
    filters = form.to_filters()
    page = service.get_catalog_page(filters, request.GET.get("page"))
    active_category = next((c for c in categories if c.slug == filters.category), None)
    return render(
        request,
        "recipes/catalog.html",
        {
            "form": form,
            "filters": filters,
            "categories": categories,
            "active_category": active_category,
            "page_obj": page,
        },
    )


def search(request):
    """Search recipes by name."""
    form = RecipeSearchForm(request.GET or None)
    query = form.query()
    page = RecipeQueryService().search(query, request.GET.get("page")) if query else None
    return render(request, "recipes/search.html", {"form": form, "query": query, "page_obj": page})


def recipe_detail(request, slug):
    """Everything about one recipe: ingredients, steps, rating and reviews."""
    service = RecipeQueryService()
    recipe = service.get_recipe_detail(slug)
    if recipe is None:
        raise Http404("Recipe not found")

    user_review = ReviewService().get_user_review(request.user, recipe)
    initial = {"rating": user_review.rating, "comment": user_review.comment} if user_review else None
    return render(
        request,
        "recipes/detail.html",
        {
            "recipe": recipe,
            "ingredients": recipe.recipe_ingredients.all(),
            "steps": recipe.steps.all(),
            "reviews": recipe.reviews.all(),
            "related": service.get_related_recipes(recipe),
            "user_review": user_review,
            "review_form": ReviewForm(initial=initial),
            "is_favorite": FavoriteService().is_favorite(request.user, recipe),
        },
    )
