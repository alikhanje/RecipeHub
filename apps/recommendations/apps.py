"""App configuration for the recommendations app.

Ingredient-based recipe recommendation algorithms.
"""

from django.apps import AppConfig


class RecommendationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.recommendations"
    label = "recommendations"
    verbose_name = "Recommendations"
