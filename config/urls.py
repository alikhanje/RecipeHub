"""Root URL configuration for RecipeHub.

Each app owns its own ``urls.py`` with an ``app_name`` namespace.

The public site is wrapped in ``i18n_patterns``: English pages keep their
plain addresses (``/recipes/``) and Russian pages get a language prefix
(``/ru/recipes/``). ``{% url %}`` and ``reverse()`` automatically produce the
address in the active language.
"""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.i18n import set_language

urlpatterns = [
    # Staff-only back office. The public website is built with custom templates.
    path("admin/", admin.site.urls),
    # Language switcher: POST {language, next} -> sets a cookie and redirects
    # to the same page in the chosen language.
    path("i18n/setlang/", set_language, name="set_language"),
]

urlpatterns += i18n_patterns(
    path("", include("apps.core.urls")),
    path("recipes/", include("apps.recipes.urls")),
    path("ingredients/", include("apps.ingredients.urls")),
    path("reviews/", include("apps.reviews.urls")),
    path("accounts/", include("apps.users.urls")),
    path("", include("apps.recommendations.urls")),
    prefix_default_language=False,
)

# Custom error page in the site's design (shown when DEBUG is off).
handler404 = "apps.core.views.page_not_found"

if settings.DEBUG:
    # Serve uploaded recipe images during development only.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
