"""Ingredient-based recipe recommendations (the Strategy pattern's Context).

Algorithm
    1. Parse the user's input ("Tomatoes, onion; garlic") into normalized,
       de-duplicated names (capped at ``max_search_ingredients``).
    2. Resolve names to Ingredient rows, also trying simple singular/plural
       variants ("tomatoes" -> "tomato"). Unrecognized names are reported.
    3. Load candidate recipes that use at least one recognized ingredient
       (one query plus one prefetch).
    4. For each candidate compute a RecipeMatch: which required ingredients
       the user has, which are missing, and the match percentage
       ``matched required / all required * 100``. Optional ingredients and
       (if configured) pantry staples are not counted as required.
    5. Let the current MatchStrategy filter and rank the matches.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from apps.core.config import get_config
from apps.ingredients.models import Ingredient
from apps.ingredients.repositories import IngredientRepository
from apps.recipes.repositories import RecipeRepository

from .strategies import MatchStrategy, RecipeMatch, get_strategy

_SEPARATORS = re.compile(r"[,;\n]+")


def parse_ingredient_input(raw: str | Iterable[str], limit: int | None = None) -> list[str]:
    """Split user input into unique normalized names, keeping the user's order."""
    parts = _SEPARATORS.split(raw) if isinstance(raw, str) else list(raw)
    names: list[str] = []
    for part in parts:
        name = Ingredient.normalize_name(part)
        if name and name not in names:
            names.append(name)
    limit = get_config().max_search_ingredients if limit is None else limit
    return names[:limit]


def name_variants(name: str) -> list[str]:
    """The name itself, then simple singular/plural forms to try."""
    variants = [name]
    if name.endswith("es"):
        variants.append(name[:-2])
    if name.endswith("s"):
        variants.append(name[:-1])
    else:
        variants.extend([f"{name}s", f"{name}es"])
    return variants


@dataclass
class RecommendationResult:
    strategy: MatchStrategy
    recognized: list[str] = field(default_factory=list)  # ingredient names as stored
    unknown: list[str] = field(default_factory=list)  # input we could not match
    matches: list[RecipeMatch] = field(default_factory=list)


class RecommendationService:
    """Context of the Strategy pattern."""

    def __init__(
        self,
        strategy: MatchStrategy | None = None,
        recipe_repository: RecipeRepository | None = None,
        ingredient_repository: IngredientRepository | None = None,
    ) -> None:
        self.strategy = strategy or get_strategy()
        self.recipes = recipe_repository or RecipeRepository()
        self.ingredients = ingredient_repository or IngredientRepository()

    def set_strategy(self, strategy: MatchStrategy) -> None:
        """Switch the matching algorithm at runtime."""
        self.strategy = strategy

    def recommend(self, raw_ingredients: str | Iterable[str], limit: int | None = None) -> RecommendationResult:
        config = get_config()
        names = parse_ingredient_input(raw_ingredients)
        result = RecommendationResult(strategy=self.strategy)
        if not names:
            return result

        available, result.unknown = self._resolve(names)
        result.recognized = sorted(i.name for i in available.values())
        if not available:
            return result

        candidates = self.recipes.find_candidates_by_ingredients(i.pk for i in available.values())
        available_ids = {i.pk for i in available.values()}
        matches = [
            self.analyze(recipe, available_ids, config.assume_staples_available)
            for recipe in candidates
        ]
        result.matches = self.strategy.select(matches)[: limit or config.recommendation_limit]
        return result

    def _resolve(self, names: list[str]) -> tuple[dict[str, Ingredient], list[str]]:
        """Map input names to Ingredient rows in a single query."""
        variants = {name: name_variants(name) for name in names}
        all_variants = {v for options in variants.values() for v in options}
        found = {i.name: i for i in self.ingredients.find_by_names(all_variants)}

        available: dict[str, Ingredient] = {}
        unknown: list[str] = []
        for name, options in variants.items():
            match = next((found[v] for v in options if v in found), None)
            if match is None:
                unknown.append(name)
            else:
                available[name] = match
        return available, unknown

    @staticmethod
    def analyze(recipe, available_ids: set[int], assume_staples: bool) -> RecipeMatch:
        """Compare one recipe (with prefetched ingredient links) to the user's set."""
        matched: list[str] = []
        missing: list[str] = []
        required = matched_required = 0
        for line in recipe.recipe_ingredients.all():
            name = line.ingredient.name
            has_it = line.ingredient_id in available_ids
            if has_it:
                matched.append(name)
            if line.is_optional or (assume_staples and line.ingredient.is_staple):
                continue  # never required
            required += 1
            if has_it:
                matched_required += 1
            else:
                missing.append(name)
        return RecipeMatch(
            recipe=recipe,
            matched=tuple(matched),
            missing=tuple(missing),
            required_count=required,
            matched_required_count=matched_required,
        )
