"""Template helpers shared by all RecipeHub templates.

Load with ``{% load recipehub_tags %}``.
"""

from django import template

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
    """75 -> "1 h 15 min", 45 -> "45 min", 0 -> "0 min"."""
    try:
        total = int(value)
    except (TypeError, ValueError):
        return ""
    hours, mins = divmod(total, 60)
    if hours and mins:
        return f"{hours} h {mins} min"
    if hours:
        return f"{hours} h"
    return f"{mins} min"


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
