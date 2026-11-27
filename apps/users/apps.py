"""App configuration for the users app.

Custom user model, registration, authentication, favorites.
"""

from django.apps import AppConfig


class UsersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.users"
    label = "users"
    verbose_name = "Users"
