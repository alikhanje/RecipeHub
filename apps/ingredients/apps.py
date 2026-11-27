"""App configuration for the ingredients app.

Shared ingredient dictionary. (The RecipeIngredient link table lives in the
recipes app because it is part of a recipe's composition.)
"""

from django.apps import AppConfig


class IngredientsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.ingredients"
    label = "ingredients"
    verbose_name = "Ingredients"
