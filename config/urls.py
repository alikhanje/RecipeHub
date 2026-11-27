"""Root URL configuration for RecipeHub.

Each app owns its own ``urls.py`` with an ``app_name`` namespace; new apps are
plugged in here as their features are implemented.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Staff-only back office. The public website is built with custom templates.
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("recipes/", include("apps.recipes.urls")),
    path("ingredients/", include("apps.ingredients.urls")),
    path("reviews/", include("apps.reviews.urls")),
    path("accounts/", include("apps.users.urls")),
    path("", include("apps.recommendations.urls")),
]

# Custom error page in the site's design (shown when DEBUG is off).
handler404 = "apps.core.views.page_not_found"

if settings.DEBUG:
    # Serve uploaded recipe images during development only.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
