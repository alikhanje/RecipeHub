"""Adapter pattern (structural) - importing recipes from external formats.

Problem
    Recipes arrive in formats RecipeHub does not control: a JSON export with
    keys like ``prep_time`` and nested ingredient objects, or a spreadsheet
    saved as CSV where all ingredients sit in one cell as free text
    ("200 g flour; 2 eggs; salt"). The import logic should not care which
    format a recipe came from.

Solution
    The import service works only with the *Target* interface
    :class:`RecipeSource`, whose ``get_recipes()`` returns internal
    :class:`~apps.recipes.dto.RecipeData` objects. Each *Adapter* wraps one
    external format (the *Adaptee*) and translates it into that interface.
    Supporting a new format = writing one new adapter class.

Participants
    Target    RecipeSource
    Adapters  JsonRecipeAdapter, CsvRecipeAdapter
    Adaptees  a parsed JSON document / CSV text in the external layout
    Client    RecipeImportService (apps/recipes/services.py)

Usage::

    source = CsvRecipeAdapter.from_file("recipes.csv")
    report = RecipeImportService().import_from(source)
"""

import csv
import io
import json
import re
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any

from django.utils.text import slugify

from apps.core.config import get_config

from .dto import IngredientLine, RecipeData


class AdapterError(ValueError):
    """The external data cannot be read at all (bad file, wrong structure)."""


# --- Shared translation helpers ----------------------------------------------

#: External category names -> internal Category slugs.
CATEGORY_ALIASES = {
    "main-course": "main-courses", "main-courses": "main-courses", "main": "main-courses",
    "mains": "main-courses", "main-dish": "main-courses", "dinner": "main-courses",
    "soup": "soups", "soups": "soups",
    "salad": "salads", "salads": "salads",
    "appetizer": "appetizers", "appetizers": "appetizers", "starter": "appetizers",
    "starters": "appetizers", "snack": "appetizers", "snacks": "appetizers",
    "dessert": "desserts", "desserts": "desserts", "sweet": "desserts", "sweets": "desserts",
    "breakfast": "breakfast", "breakfasts": "breakfast", "brunch": "breakfast",
}

#: External unit spellings -> internal RecipeIngredient.Unit values.
UNIT_ALIASES = {
    "g": "g", "gram": "g", "grams": "g", "gr": "g",
    "kg": "kg", "kilogram": "kg", "kilograms": "kg",
    "ml": "ml", "milliliter": "ml", "milliliters": "ml", "millilitre": "ml", "millilitres": "ml",
    "l": "l", "liter": "l", "liters": "l", "litre": "l", "litres": "l",
    "tsp": "tsp", "teaspoon": "tsp", "teaspoons": "tsp",
    "tbsp": "tbsp", "tablespoon": "tbsp", "tablespoons": "tbsp",
    "cup": "cup", "cups": "cup",
    "pcs": "pcs", "pc": "pcs", "piece": "pcs", "pieces": "pcs",
    "clove": "clove", "cloves": "clove",
    "slice": "slice", "slices": "slice",
    "pinch": "pinch", "pinches": "pinch",
    "handful": "handful", "handfuls": "handful",
    # Russian spellings (for recipes typed on the Russian version of the site).
    "г": "g", "гр": "g", "грамм": "g", "граммов": "g",
    "кг": "kg", "мл": "ml", "л": "l",
    "ч.л": "tsp", "чл": "tsp", "ст.л": "tbsp", "стл": "tbsp",
    "стакан": "cup", "стакана": "cup", "стаканов": "cup",
    "шт": "pcs",
    "зубчик": "clove", "зубчика": "clove", "зубчиков": "clove",
    "ломтик": "slice", "ломтика": "slice", "ломтиков": "slice",
    "щепотка": "pinch", "щепотки": "pinch",
    "горсть": "handful", "горсти": "handful",
}

_OPTIONAL_MARK = re.compile(r"\(\s*(?:optional|по желанию|необязательно)\s*\)", re.IGNORECASE)
_TO_TASTE = (" to taste", " по вкусу")
_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?$")
_FRACTION = re.compile(r"^\d+/\d+$")
# A comma starts the note, except a decimal comma such as "0,5 кг".
_NOTE_SEPARATOR = re.compile(r"(?<!\d),|,(?!\d)")


def resolve_category(raw: str) -> str:
    """"Main Course" -> "main-courses". Unknown names are returned slugified."""
    slug = slugify(str(raw))
    return CATEGORY_ALIASES.get(slug, slug)


def normalize_unit(raw: str) -> str | None:
    """"Tablespoons" -> "tbsp"; ``None`` if the unit is not recognized."""
    return UNIT_ALIASES.get(str(raw).strip().lower().rstrip("."))


def parse_quantity(raw: Any) -> Decimal | None:
    """Parse 2, 1.5, "0,5", "1/2" or "1 1/2" into a Decimal (None if empty)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if isinstance(raw, bool):
        raise ValueError(f"invalid quantity {raw!r}")
    if isinstance(raw, (int, float, Decimal)):
        return Decimal(str(raw))
    total = Fraction(0)
    try:
        for part in str(raw).replace(",", ".").split():
            total += Fraction(part)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"invalid quantity {raw!r}") from exc
    return (Decimal(total.numerator) / Decimal(total.denominator)).quantize(Decimal("0.01"))


def parse_ingredient_line(text: str) -> IngredientLine:
    """Parse free text such as "2 tbsp parsley, chopped (optional)".

    Format: ``[quantity] [unit] name[, note] [(optional)]``. Russian input is
    understood too: "2 ст. л. петрушки, рубленой (по желанию)".
    """
    text = str(text).strip()
    is_optional = bool(_OPTIONAL_MARK.search(text))
    text = _OPTIONAL_MARK.sub("", text).strip()
    main, note = (_NOTE_SEPARATOR.split(text, maxsplit=1) + [""])[:2]
    tokens = main.split()

    quantity = None
    unit = ""
    if tokens and (_NUMBER.match(tokens[0]) or _FRACTION.match(tokens[0])):
        quantity_tokens = [tokens.pop(0)]
        if tokens and _FRACTION.match(tokens[0]) and not _FRACTION.match(quantity_tokens[0]):
            quantity_tokens.append(tokens.pop(0))  # "1 1/2"
        quantity = parse_quantity(" ".join(quantity_tokens))
        if (len(tokens) >= 2 and normalize_unit(tokens[0]) is None
                and normalize_unit(tokens[0] + tokens[1]) is not None):
            tokens[:2] = [tokens[0] + tokens[1]]  # "ст. л." -> "ст.л."
        if tokens and normalize_unit(tokens[0]) is not None:
            if len(tokens) == 1:  # "200 g" - a unit but no ingredient
                raise ValueError(f"no ingredient name in {text!r}")
            unit = normalize_unit(tokens.pop(0))

    name = " ".join(tokens)
    for suffix in _TO_TASTE:
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    if not name:
        raise ValueError(f"no ingredient name in {text!r}")
    return IngredientLine(name=name, quantity=quantity, unit=unit,
                          note=note.strip(), is_optional=is_optional)


def _to_int(value: Any, field: str, default: int | None = 0) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        return int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field} must be a whole number, got {value!r}") from exc


def _difficulty(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    return text or None


def _to_decimal(value: Any, field: str) -> Decimal | None:
    """Optional decimal such as 12.5 or "12,5"; ``None`` if empty."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc


def _nutrition(source: dict) -> dict:
    """Translate calories / protein / fat / carbs into RecipeData fields."""
    return {
        "calories": _to_int(source.get("calories"), "calories", default=None),
        "protein_grams": _to_decimal(source.get("protein"), "protein"),
        "fat_grams": _to_decimal(source.get("fat"), "fat"),
        "carbs_grams": _to_decimal(source.get("carbs"), "carbs"),
    }


# --- Target interface ----------------------------------------------------------


class RecipeSource(ABC):
    """Target: anything that can supply recipes in the internal format.

    Records that cannot be translated are skipped and described in
    ``errors``, so one bad row does not block a whole import.
    """

    def __init__(self) -> None:
        self.errors: list[str] = []

    @abstractmethod
    def get_recipes(self) -> list[RecipeData]:
        """Return all translatable recipes."""


# --- Adapters -------------------------------------------------------------------


class JsonRecipeAdapter(RecipeSource):
    """Adapts a JSON export into :class:`RecipeData` objects.

    Accepted layout (a bare list of recipes is also accepted)::

        {"recipes": [{
            "title": "...", "category": "Dessert", "description": "...",
            "prep_time": 15, "cook_time": 25, "servings": 8, "difficulty": "easy",
            "ingredients": [{"name": "flour", "quantity": 200, "unit": "grams",
                             "note": "sifted", "optional": false}],
            "steps": ["...", "..."],
            "image_url": "https://...",                         (optional)
            "video_url": "https://www.youtube.com/watch?v=...",  (optional)
            "nutrition": {"calories": 450, "protein": 30,       (optional,
                          "fat": 18, "carbs": 40}                per serving)
        }]}
    """

    def __init__(self, document: Any) -> None:
        super().__init__()
        if isinstance(document, dict):
            items = document.get("recipes")
        else:
            items = document
        if not isinstance(items, list):
            raise AdapterError('JSON must be a list of recipes or an object with a "recipes" list.')
        self._items = items  # the adaptee

    @classmethod
    def from_text(cls, text: str) -> "JsonRecipeAdapter":
        try:
            return cls(json.loads(text))
        except json.JSONDecodeError as exc:
            raise AdapterError(f"Invalid JSON: {exc}") from exc

    @classmethod
    def from_file(cls, path: Path | str) -> "JsonRecipeAdapter":
        return cls.from_text(_read_text(path))

    def get_recipes(self) -> list[RecipeData]:
        self.errors = []
        recipes = []
        for number, item in enumerate(self._items, start=1):
            try:
                recipes.append(self._convert(item))
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                label = item.get("title", f"#{number}") if isinstance(item, dict) else f"#{number}"
                self.errors.append(f"Recipe {label}: {_describe(exc)}")
        return recipes

    def _convert(self, item: dict) -> RecipeData:
        return RecipeData(
            title=str(item["title"]).strip(),
            category_slug=resolve_category(item["category"]),
            description=str(item.get("description", "")).strip(),
            prep_time_minutes=_to_int(item.get("prep_time"), "prep_time"),
            cook_time_minutes=_to_int(item.get("cook_time"), "cook_time"),
            servings=_to_int(item.get("servings"), "servings", default=None),
            difficulty=_difficulty(item.get("difficulty")),
            ingredients=tuple(self._convert_ingredient(entry) for entry in item["ingredients"]),
            steps=tuple(str(step).strip() for step in item.get("steps", []) if str(step).strip()),
            image_url=str(item.get("image_url") or item.get("image") or "").strip(),
            video_url=str(item.get("video_url") or item.get("video") or "").strip(),
            **_nutrition(item.get("nutrition") or {}),
        )

    @staticmethod
    def _convert_ingredient(entry: Any) -> IngredientLine:
        if isinstance(entry, str):  # free-text lines are accepted too
            return parse_ingredient_line(entry)
        raw_unit = str(entry.get("unit") or "").strip()
        note = str(entry.get("note") or "").strip()
        unit = normalize_unit(raw_unit) if raw_unit else ""
        if unit is None:  # unknown unit: keep the information in the note
            unit, note = "", f"{raw_unit} {note}".strip()
        return IngredientLine(
            name=str(entry["name"]).strip(),
            quantity=parse_quantity(entry.get("quantity")),
            unit=unit,
            note=note,
            is_optional=bool(entry.get("optional", False)),
        )


class CsvRecipeAdapter(RecipeSource):
    """Adapts a flat CSV spreadsheet (one recipe per row) into RecipeData.

    Columns: ``title, category, description, prep_time, cook_time, servings,
    difficulty, ingredients, steps`` and optionally ``image_url``,
    ``video_url``, ``calories``, ``protein``, ``fat``, ``carbs``.

    * ``ingredients`` - lines separated by ``;``, each in the free-text form
      accepted by :func:`parse_ingredient_line`, e.g.
      ``200 g flour; 2 eggs, beaten; salt; 1 tbsp parsley (optional)``
    * ``steps`` - steps separated by ``|``
    """

    REQUIRED_COLUMNS = frozenset({"title", "category", "description", "ingredients", "steps"})
    INGREDIENT_SEPARATOR = ";"
    STEP_SEPARATOR = "|"

    def __init__(self, text: str) -> None:
        super().__init__()
        self._text = text.lstrip("﻿")  # the adaptee (Excel adds a BOM)
        header = next(csv.reader(io.StringIO(self._text)), [])
        missing = self.REQUIRED_COLUMNS - {column.strip().lower() for column in header}
        if missing:
            raise AdapterError(f"CSV is missing column(s): {', '.join(sorted(missing))}")

    @classmethod
    def from_file(cls, path: Path | str) -> "CsvRecipeAdapter":
        return cls(_read_text(path))

    def get_recipes(self) -> list[RecipeData]:
        self.errors = []
        recipes = []
        reader = csv.DictReader(io.StringIO(self._text))
        reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
        for row in reader:
            line_number = reader.line_num
            try:
                recipes.append(self._convert(row))
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                self.errors.append(f"CSV line {line_number}: {_describe(exc)}")
        return recipes

    def _convert(self, row: dict[str, str]) -> RecipeData:
        title = (row.get("title") or "").strip()
        if not title:
            raise ValueError("title is empty")
        ingredients = tuple(
            parse_ingredient_line(part)
            for part in (row.get("ingredients") or "").split(self.INGREDIENT_SEPARATOR)
            if part.strip()
        )
        steps = tuple(
            step.strip()
            for step in (row.get("steps") or "").split(self.STEP_SEPARATOR)
            if step.strip()
        )
        return RecipeData(
            title=title,
            category_slug=resolve_category(row.get("category") or ""),
            description=(row.get("description") or "").strip(),
            prep_time_minutes=_to_int(row.get("prep_time"), "prep_time"),
            cook_time_minutes=_to_int(row.get("cook_time"), "cook_time"),
            servings=_to_int(row.get("servings"), "servings", default=None),
            difficulty=_difficulty(row.get("difficulty")),
            ingredients=ingredients,
            steps=steps,
            image_url=(row.get("image_url") or "").strip(),
            video_url=(row.get("video_url") or "").strip(),
            **_nutrition(row),
        )


# --- File helpers -----------------------------------------------------------------

ADAPTERS_BY_EXTENSION: dict[str, type[RecipeSource]] = {
    ".json": JsonRecipeAdapter,
    ".csv": CsvRecipeAdapter,
}


def _describe(exc: Exception) -> str:
    if isinstance(exc, KeyError):
        return f"missing field {exc.args[0]!r}"
    return str(exc)


def _read_text(path: Path | str) -> str:
    """Read a UTF-8 file, refusing files above the configured size limit."""
    path = Path(path)
    try:
        size = path.stat().st_size
        limit = get_config().import_max_file_bytes
        if size > limit:
            raise AdapterError(f"{path.name} is {size} bytes; the limit is {limit} bytes.")
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise AdapterError(f"Cannot read {path}: {exc}") from exc


def adapter_for_file(path: Path | str) -> RecipeSource:
    """Pick the adapter by file extension (.json or .csv)."""
    path = Path(path)
    adapter_class = ADAPTERS_BY_EXTENSION.get(path.suffix.lower())
    if adapter_class is None:
        supported = ", ".join(ADAPTERS_BY_EXTENSION)
        raise AdapterError(f"Unsupported file type {path.suffix!r}; use {supported}.")
    return adapter_class.from_file(path)
