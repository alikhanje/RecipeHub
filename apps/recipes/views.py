"""Views of the recipes app: catalog, search, recipe details and user recipes.

Views stay thin: validate input with a form, call a service, render a
template. They contain no query or business logic of their own.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext
from django.views.decorators.http import require_POST

from apps.reviews.forms import ReviewForm
from apps.reviews.services import ReviewService
from apps.users.services import FavoriteService

from .factories import RecipeValidationError, UnknownCategoryError
from .forms import CatalogFilterForm, RecipeSearchForm, RecipeSubmissionForm
from .services import RecipeQueryService, RecipeSubmissionService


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
    """Everything about one recipe: ingredients, steps, nutrition, video, reviews."""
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
            "is_author": request.user.is_authenticated and recipe.author_id == request.user.pk,
            "can_delete": RecipeSubmissionService.can_delete(request.user, recipe),
        },
    )


@login_required
def submit_recipe(request):
    """Form for logged-in users to share their own recipe."""
    form = RecipeSubmissionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            recipe = RecipeSubmissionService().submit(
                request.user, form.to_recipe_data(), form.cleaned_data.get("image")
            )
        except (RecipeValidationError, UnknownCategoryError) as exc:
            # Category rules from the Factory, e.g. "soups recipes need a cooking time".
            message = str(exc).split(": ", 1)[-1]
            form.add_error(None, message[:1].upper() + message[1:])
        else:
            messages.success(request, gettext("Thank you! “%(title)s” has been published.") % {"title": recipe.title})
            return redirect("recipes:detail", slug=recipe.slug)
    return render(request, "recipes/submit.html", {"form": form})


@login_required
def my_recipes(request):
    """Recipes the current user has shared."""
    recipes = RecipeSubmissionService().list_for_user(request.user)
    return render(request, "recipes/my_recipes.html", {"recipes": recipes})


@require_POST
def delete_recipe(request, slug):
    """Delete a recipe; only its author (or staff) may do this."""
    recipe = RecipeQueryService().recipes.get_by_slug(slug)
    if recipe is None:
        raise Http404("Recipe not found")
    if not request.user.is_authenticated:
        return redirect_to_login(reverse("recipes:detail", args=[slug]))
    RecipeSubmissionService().delete(request.user, recipe)  # PermissionDenied -> 403
    messages.info(request, gettext("“%(title)s” has been deleted.") % {"title": recipe.title})
    return redirect("recipes:mine")
