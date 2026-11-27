"""App configuration for the recipes app.

Recipe catalog, recipe details, recipe search.
"""

from django.apps import AppConfig


class RecipesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.recipes"
    label = "recipes"
    verbose_name = "Recipes"
