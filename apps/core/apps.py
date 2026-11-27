"""App configuration for the core app.

Shared components: design-pattern infrastructure, home page, common utilities.
"""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.core"
    label = "core"
    verbose_name = "Core"
