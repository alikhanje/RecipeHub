"""Bridge from Django's model signals to the application's rating events.

Reviews can disappear in several ways, not only through ReviewService:

* a user deletes their own review on the website (ReviewService);
* staff delete a review in the admin;
* a user account is deleted, and Django removes its reviews (CASCADE).

Every one of these deletes a Review row, so listening to ``post_delete``
publishes :class:`RatingDeleted` for all of them. The usual observers then
recalculate the recipe's rating and refresh the popular-recipes cache, so the
cached statistics can never go stale.
"""

from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.core.patterns.observer import get_event_manager

from .events import RatingDeleted
from .models import Review


@receiver(post_delete, sender=Review, dispatch_uid="reviews_publish_rating_deleted")
def publish_rating_deleted(sender, instance: Review, **kwargs) -> None:
    get_event_manager().notify(RatingDeleted(recipe_id=instance.recipe_id, user_id=instance.user_id))
