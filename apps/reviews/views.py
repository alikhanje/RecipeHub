"""Views for submitting and deleting reviews (POST only, login required)."""

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext
from django.views.decorators.http import require_POST

from apps.recipes.repositories import RecipeRepository

from .forms import ReviewForm
from .services import ReviewService


def _get_recipe_or_404(slug):
    recipe = RecipeRepository().get_by_slug(slug)
    if recipe is None:
        raise Http404("Recipe not found")
    return recipe


def _reviews_url(slug) -> str:
    return reverse("recipes:detail", args=[slug]) + "#reviews"


@require_POST
def submit_review(request, slug):
    """Create or update the current user's rating and review."""
    recipe = _get_recipe_or_404(slug)
    if not request.user.is_authenticated:
        # After logging in, the user returns to the recipe (not to this POST-only URL).
        return redirect_to_login(reverse("recipes:detail", args=[slug]))

    form = ReviewForm(request.POST)
    if form.is_valid():
        ReviewService().submit_review(
            request.user, recipe, form.cleaned_data["rating"], form.cleaned_data["comment"]
        )
        messages.success(request, gettext("Thanks! Your review has been saved."))
    else:
        first_error = next(iter(form.errors.values()))[0]
        messages.error(request, gettext("Your review was not saved: %(error)s") % {"error": first_error})
    return redirect(_reviews_url(slug))


@require_POST
def delete_review(request, slug):
    """Delete the current user's own review."""
    recipe = _get_recipe_or_404(slug)
    if not request.user.is_authenticated:
        return redirect_to_login(reverse("recipes:detail", args=[slug]))

    if ReviewService().delete_review(request.user, recipe):
        messages.info(request, gettext("Your review has been deleted."))
    return redirect(_reviews_url(slug))
