"""Strategy pattern (behavioral) - interchangeable ingredient-matching algorithms.

Problem
    "Find recipes for the ingredients I have" can mean different things:
    only recipes I can cook right now, recipes I can *almost* cook, or
    everything ranked by how well it fits. Hard-coding all variants into one
    function with flags makes it long and hard to extend.

Solution
    The recommendation service (the *Context*) does the shared work once:
    it compares every candidate recipe with the user's ingredients and
    produces :class:`RecipeMatch` objects. Choosing and ordering the results
    is delegated to a *Strategy* object. Strategies can be swapped at runtime
    (``service.set_strategy(...)``) and new ones are added with
    ``@register_strategy`` - the service itself never changes.

Participants
    Strategy           MatchStrategy (abstract ``select(matches)``)
    Concrete strategies ExactMatchStrategy, PartialMatchStrategy, BestMatchStrategy
    Context            RecommendationService (apps/recommendations/services.py)
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

from apps.core.config import get_config


@dataclass(frozen=True)
class RecipeMatch:
    """How one recipe compares with the user's ingredients.

    Only *required* ingredients count towards the match percentage:
    optional ingredients (garnishes) and assumed pantry staples (salt,
    pepper, water) are never "missing".
    """

    recipe: object  # apps.recipes.models.Recipe (kept generic for easy unit testing)
    matched: tuple[str, ...]  # recipe ingredients the user has (required or optional)
    missing: tuple[str, ...]  # required ingredients the user lacks
    required_count: int
    matched_required_count: int

    @property
    def match_percent(self) -> int:
        if self.required_count == 0:
            return 100
        return round(100 * self.matched_required_count / self.required_count)

    @property
    def is_complete(self) -> bool:
        """The user can cook this recipe right now."""
        return not self.missing

    @property
    def rating(self) -> float:
        return float(getattr(self.recipe, "average_rating", 0) or 0)

    @property
    def title(self) -> str:
        return str(getattr(self.recipe, "title", ""))


class MatchStrategy(ABC):
    """Strategy interface: choose and order recipe matches."""

    key: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str]

    @abstractmethod
    def select(self, matches: Sequence[RecipeMatch]) -> list[RecipeMatch]:
        """Return the matches to show, best first."""


# --- Registry: makes strategies switchable by name and easy to extend ----------

_REGISTRY: dict[str, type[MatchStrategy]] = {}


def register_strategy(strategy_class: type[MatchStrategy]) -> type[MatchStrategy]:
    """Class decorator that makes a strategy available by its ``key``."""
    _REGISTRY[strategy_class.key] = strategy_class
    return strategy_class


def get_strategy(key: str | None = None) -> MatchStrategy:
    """Strategy instance for ``key``; unknown/empty keys give the configured default."""
    if key in _REGISTRY:
        return _REGISTRY[key]()
    default_key = get_config().default_match_strategy
    if default_key not in _REGISTRY:
        raise ImproperlyConfigured(f"Unknown default_match_strategy {default_key!r}")
    return _REGISTRY[default_key]()


def available_strategies() -> list[type[MatchStrategy]]:
    return list(_REGISTRY.values())


# --- Concrete strategies -------------------------------------------------------------


@register_strategy
class ExactMatchStrategy(MatchStrategy):
    key = "exact"
    label = _("Exact match")
    description = _("Only recipes you can cook right now with the ingredients you have.")

    def select(self, matches: Sequence[RecipeMatch]) -> list[RecipeMatch]:
        complete = [m for m in matches if m.is_complete]
        return sorted(complete, key=lambda m: (-m.matched_required_count, -m.rating, m.title))


@register_strategy
class PartialMatchStrategy(MatchStrategy):
    key = "partial"
    label = _("Partial match")
    description = _("Recipes that use some of your ingredients - you only need to buy a few more.")

    def __init__(self, min_percent: int | None = None) -> None:
        self.min_percent = (
            get_config().partial_match_min_percent if min_percent is None else min_percent
        )

    def select(self, matches: Sequence[RecipeMatch]) -> list[RecipeMatch]:
        partial = [
            m for m in matches
            if not m.is_complete
            and m.matched_required_count > 0
            and m.match_percent >= self.min_percent
        ]
        # Fewest ingredients to buy first.
        return sorted(partial, key=lambda m: (len(m.missing), -m.match_percent, -m.rating, m.title))


@register_strategy
class BestMatchStrategy(MatchStrategy):
    key = "best"
    label = _("Best match")
    description = _("All recipes that use your ingredients, ranked by match percentage.")

    def select(self, matches: Sequence[RecipeMatch]) -> list[RecipeMatch]:
        relevant = [m for m in matches if m.matched_required_count > 0 or m.is_complete]
        return sorted(relevant, key=lambda m: (-m.match_percent, len(m.missing), -m.rating, m.title))
