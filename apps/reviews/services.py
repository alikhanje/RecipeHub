"""Business logic for ratings and reviews."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext

from apps.core.patterns.observer import EventManager, get_event_manager

from .events import RatingSubmitted
from .models import MAX_RATING, MIN_RATING, Review
from .repositories import ReviewRepository

MAX_COMMENT_LENGTH = 2000


class ReviewService:
    """Submits ratings and publishes :class:`RatingSubmitted` events.

    The service only saves the review and announces it. Everything that must
    happen afterwards (recalculating the average, refreshing caches, logging)
    is done by observers, so this class never needs to change when a new
    reaction is added.
    """

    def __init__(
        self,
        review_repository: ReviewRepository | None = None,
        event_manager: EventManager | None = None,
    ) -> None:
        self.reviews = review_repository or ReviewRepository()
        self.events = event_manager or get_event_manager()

    def submit_review(self, user, recipe, rating: int, comment: str = "") -> Review:
        """Create or update the user's single review of ``recipe``."""
        self._require_login(user)
        if isinstance(rating, bool) or not isinstance(rating, int) or not MIN_RATING <= rating <= MAX_RATING:
            raise ValidationError(gettext("Rating must be a whole number from %(min)s to %(max)s.")
                                  % {"min": MIN_RATING, "max": MAX_RATING})
        comment = (comment or "").strip()
        if len(comment) > MAX_COMMENT_LENGTH:
            raise ValidationError(gettext("Comment is limited to %(max)s characters.") % {"max": MAX_COMMENT_LENGTH})

        # Saving and the observers' updates succeed or fail together.
        with transaction.atomic():
            review, created = self.reviews.save_review(user, recipe, rating, comment)
            self.events.notify(
                RatingSubmitted(recipe_id=recipe.pk, user_id=user.pk, rating=rating, is_new=created)
            )
        return review

    def delete_review(self, user, recipe) -> bool:
        """Remove the user's own review. Returns False if there was none.

        The RatingDeleted event is published by the ``post_delete`` signal
        bridge (apps/reviews/signals.py), which also covers deletions made in
        the admin or by cascading deletes - so it is not published here again.
        """
        self._require_login(user)
        with transaction.atomic():
            return self.reviews.delete_for(user, recipe)

    def get_user_review(self, user, recipe) -> Review | None:
        """The user's review of ``recipe`` (``None`` for anonymous users)."""
        if user is None or not user.is_authenticated:
            return None
        return self.reviews.get_for(user, recipe)

    @staticmethod
    def _require_login(user) -> None:
        if user is None or not user.is_authenticated:
            raise PermissionDenied("You must be logged in to rate recipes.")
