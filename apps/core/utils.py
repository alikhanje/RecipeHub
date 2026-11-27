"""Small helpers shared by several apps."""

from django.db import models
from django.utils.text import slugify


def unique_slugify(instance: models.Model, value: str, field_name: str = "slug") -> str:
    """Return a slug for ``value`` that is unique for the instance's model.

    "Tomato Soup" -> "tomato-soup"; if that is taken -> "tomato-soup-2", etc.
    The instance itself is excluded, so re-saving an object keeps its slug.
    """
    max_length = instance._meta.get_field(field_name).max_length
    # Leave room for a "-NN" suffix.
    base = slugify(value)[: max_length - 4].strip("-") or "item"
    queryset = type(instance)._default_manager.exclude(pk=instance.pk)

    slug = base
    suffix = 2
    while queryset.filter(**{field_name: slug}).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug
