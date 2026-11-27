"""Concrete observers reacting to rating events (Observer pattern in use).

Flow when a user submits (or deletes) a rating::

    ReviewService.submit_review() / delete_review()
        -> saves / deletes the Review
        -> EventManager.notify(RatingSubmitted | RatingDeleted)
              1. RatingRecalculationObserver   - recompute average_rating / rating_count
              2. PopularRecipesCacheObserver   - drop the cached "popular recipes" list
              3. RatingAuditLogObserver        - write a log line

The order matters: the cache is cleared after the new average is saved, so
the next home page request rebuilds the list with the updated rating.
"""

import logging

from apps.core.patterns.observer import Event, EventManager, Observer
from apps.recipes.repositories import RecipeRepository
from apps.recipes.services import RecipeQueryService

from .events import RatingDeleted, RatingSubmitted

logger = logging.getLogger(__name__)

#: Every event after which a recipe's rating statistics change.
RATING_EVENTS = (RatingSubmitted, RatingDeleted)


class RatingRecalculationObserver(Observer):
    """Recalculates the recipe's cached rating statistics."""

    def __init__(self, recipe_repository: RecipeRepository | None = None) -> None:
        self.recipes = recipe_repository or RecipeRepository()

    def update(self, event: Event) -> None:
        recipe = self.recipes.get_by_id(event.recipe_id)
        if recipe is not None:
            self.recipes.update_rating_stats(recipe)


class PopularRecipesCacheObserver(Observer):
    """Invalidates the cached popular-recipes list so new ratings show up."""

    def update(self, event: Event) -> None:
        RecipeQueryService.invalidate_popular_cache()


class RatingAuditLogObserver(Observer):
    """Writes an audit log entry for every rating change."""

    def update(self, event: Event) -> None:
        if isinstance(event, RatingDeleted):
            logger.info("Rating deleted: user=%s recipe=%s", event.user_id, event.recipe_id)
            return
        logger.info(
            "Rating %s: user=%s recipe=%s stars=%s",
            "created" if event.is_new else "updated",
            event.user_id,
            event.recipe_id,
            event.rating,
        )


def register_observers(event_manager: EventManager) -> None:
    """Subscribe the reviews observers (called once from ReviewsConfig.ready).

    One instance of each observer listens to all rating events. Calling this
    twice does not subscribe anything twice.
    """
    existing = {
        type(observer): observer
        for event_type in RATING_EVENTS
        for observer in event_manager.observers_for(event_type)
    }
    observers = [
        existing.get(observer_class) or observer_class()
        for observer_class in (
            RatingRecalculationObserver,
            PopularRecipesCacheObserver,
            RatingAuditLogObserver,
        )
    ]
    for event_type in RATING_EVENTS:
        for observer in observers:
            event_manager.subscribe(event_type, observer)  # ignores duplicates
