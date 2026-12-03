"""Template helpers shared by all RecipeHub templates.

Load with ``{% load recipehub_tags %}``.
"""

from django import template
from django.conf import settings
from django.urls import translate_url
from django.utils.translation import get_language, gettext

register = template.Library()


@register.filter
def fill_step(percent):
    """Round a percentage to the nearest 5 (0, 5, ... 100) for ``data-fill``.

    The CSS has one rule per step, so bars and stars can be drawn without
    inline ``style`` attributes, which the Content Security Policy forbids.
    """
    try:
        value = max(0.0, min(100.0, float(percent)))
    except (TypeError, ValueError):
        return 0
    return int(round(value / 5) * 5)


@register.inclusion_tag("partials/star_rating.html")
def star_rating(value, count=None, size="md"):
    """Five stars filled to ``value`` (0-5), optionally followed by "(count)"."""
    try:
        rating = max(0.0, min(5.0, float(value or 0)))
    except (TypeError, ValueError):
        rating = 0.0
    return {"rating": rating, "percent": fill_step(rating / 5 * 100), "count": count, "size": size}


@register.filter
def minutes(value):
    """75 -> "1 h 15 min", 45 -> "45 min", 0 -> "0 min" (in the active language)."""
    try:
        total = int(value)
    except (TypeError, ValueError):
        return ""
    hours, mins = divmod(total, 60)
    if hours and mins:
        return gettext("%(hours)s h %(minutes)s min") % {"hours": hours, "minutes": mins}
    if hours:
        return gettext("%(hours)s h") % {"hours": hours}
    return gettext("%(minutes)s min") % {"minutes": mins}


@register.simple_tag(takes_context=True)
def query_replace(context, **changes):
    """Current query string with some parameters replaced, e.g. ``?{% query_replace page=2 %}``.

    Keeps the active filters when moving between pages.
    """
    params = context["request"].GET.copy()
    for key, value in changes.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    return params.urlencode()


@register.simple_tag(takes_context=True)
def default_language_path(context):
    """The current page's address in the default language (English, no prefix).

    The language switcher posts this as ``next``. Django's ``set_language``
    view runs in the default language, so it can only translate addresses it
    understands in that language: given "/ru/recipes/" it would keep the
    Russian prefix and switching back to English would not work.
    """
    request = context["request"]
    path = request.get_full_path()
    translated = translate_url(path, settings.LANGUAGE_CODE)
    current = get_language()
    prefix = f"/{current}/"
    if translated == path and current != settings.LANGUAGE_CODE and path.startswith(prefix):
        translated = "/" + path[len(prefix):]  # e.g. a 404 page that resolves to no view
    return translated
