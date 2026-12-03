"""Views of the users app: registration, login/logout and favorites."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView, redirect_to_login
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render, resolve_url
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.recipes.repositories import RecipeRepository

from .forms import LoginForm, SignUpForm
from .services import FavoriteService
from .throttling import LoginThrottle


def _safe_next_url(request, default: str) -> str:
    """The ``next`` parameter if it points to this site, else ``default``.

    Prevents "open redirect" attacks such as ``?next=https://evil.example``.
    """
    candidate = request.POST.get("next") or request.GET.get("next")
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return resolve_url(default)


def signup(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, gettext("Welcome to RecipeHub, %(name)s!") % {"name": user.username})
        return redirect(_safe_next_url(request, "core:home"))
    return render(request, "users/signup.html", {"form": form, "next": request.GET.get("next", "")})


class RecipeHubLoginView(LoginView):
    template_name = "users/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True  # logged-in users skip the form

    def post(self, request, *args, **kwargs):
        throttle = LoginThrottle.for_request(request)
        if throttle.is_locked():
            # Do not even check the password while locked.
            context = self.get_context_data(form=self.get_form_class()(request))
            context["lockout_message"] = gettext(
                "Too many failed login attempts. Please wait %(minutes)s minutes and try again."
            ) % {"minutes": throttle.lockout_minutes}
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        LoginThrottle.for_request(self.request).reset()
        messages.success(self.request, gettext("Welcome back, %(name)s!") % {"name": form.get_user().username})
        return super().form_valid(form)

    def form_invalid(self, form):
        if self.request.POST.get("username"):
            LoginThrottle.for_request(self.request).register_failure()
        return super().form_invalid(form)


class RecipeHubLogoutView(LogoutView):
    """Logout only accepts POST (Django default) so links cannot log users out."""

    next_page = "core:home"

    def post(self, request, *args, **kwargs):
        messages.info(request, gettext("You have been logged out."))
        return super().post(request, *args, **kwargs)


@require_POST
def toggle_favorite(request, slug):
    """Save or un-save a recipe. Returns JSON for fetch() requests, else redirects."""
    recipe = RecipeRepository().get_by_slug(slug)
    if recipe is None:
        raise Http404("Recipe not found")
    recipe_url = reverse("recipes:detail", args=[slug])
    wants_json = "application/json" in request.headers.get("Accept", "")

    if not request.user.is_authenticated:
        if wants_json:
            login_url = f"{resolve_url('users:login')}?next={recipe_url}"
            return JsonResponse({"error": "login_required", "login_url": login_url}, status=401)
        return redirect_to_login(recipe_url)

    is_favorite = FavoriteService().toggle(request.user, recipe)
    if wants_json:
        return JsonResponse({"is_favorite": is_favorite})
    message = (gettext("%(title)s saved to your favorites.") if is_favorite
               else gettext("%(title)s removed from your favorites."))
    messages.success(request, message % {"title": recipe.title})
    return redirect(_safe_next_url(request, recipe_url))


@login_required
def favorites(request):
    recipes = FavoriteService().list_recipes(request.user)
    return render(request, "users/favorites.html", {"recipes": recipes})
