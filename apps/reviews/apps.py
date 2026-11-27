"""App configuration for the reviews app.

User ratings and written reviews.
"""

from django.apps import AppConfig


class ReviewsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    # Apps live inside the ``apps`` package, so the full dotted path is used
    # as ``name`` while ``label`` keeps short table names (e.g. recipes_recipe).
    name = "apps.reviews"
    label = "reviews"
    verbose_name = "Reviews"

    def ready(self) -> None:
        # Connect the rating observers to the application-wide event manager.
        from apps.core.patterns.observer import get_event_manager

        from . import signals  # noqa: F401  (connects the post_delete -> RatingDeleted bridge)
        from .observers import register_observers

        register_observers(get_event_manager())
