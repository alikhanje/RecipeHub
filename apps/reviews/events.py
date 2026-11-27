"""Events published by the reviews app."""

from dataclasses import dataclass

from apps.core.patterns.observer import Event


@dataclass(frozen=True)
class RatingSubmitted(Event):
    """A user created or changed their rating of a recipe."""

    recipe_id: int
    user_id: int
    rating: int
    is_new: bool  # False when an existing review was updated


@dataclass(frozen=True)
class RatingDeleted(Event):
    """A user removed their review (and rating) of a recipe."""

    recipe_id: int
    user_id: int
