"""Adapter pattern: translating external JSON/CSV into RecipeData (no database)."""

import json
from decimal import Decimal

import pytest

from apps.recipes.adapters import (
    AdapterError,
    CsvRecipeAdapter,
    JsonRecipeAdapter,
    RecipeSource,
    adapter_for_file,
    normalize_unit,
    parse_ingredient_line,
    parse_quantity,
    resolve_category,
)
from apps.recipes.dto import IngredientLine, RecipeData

pytestmark = pytest.mark.unit

CSV_HEADER = "title,category,description,prep_time,cook_time,servings,difficulty,ingredients,steps\n"


# --- helpers -------------------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Main Course", "main-courses"), ("Dessert", "desserts"), ("starters", "appetizers"),
     ("soups", "soups"), ("Unknown Thing", "unknown-thing")],
)
def test_resolve_category(raw, expected):
    assert resolve_category(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Tablespoons", "tbsp"), ("grams", "g"), ("cloves", "clove"), ("tsp.", "tsp"), ("bunch", None),
     ("г", "g"), ("мл", "ml"), ("ст.л.", "tbsp"), ("стакана", "cup"), ("шт", "pcs"), ("щепотка", "pinch")],
)
def test_normalize_unit(raw, expected):
    assert normalize_unit(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(2, Decimal("2")), (1.5, Decimal("1.5")), ("0,5", Decimal("0.50")),
     ("1/2", Decimal("0.50")), ("1 1/2", Decimal("1.50")), ("", None), (None, None)],
)
def test_parse_quantity(raw, expected):
    assert parse_quantity(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "1/0", True])
def test_parse_quantity_rejects_garbage(raw):
    with pytest.raises(ValueError):
        parse_quantity(raw)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("200 g flour", IngredientLine("flour", Decimal("200"), "g")),
        ("2 eggs, beaten", IngredientLine("eggs", Decimal("2"), "", "beaten")),
        ("salt", IngredientLine("salt")),
        ("black pepper to taste", IngredientLine("black pepper")),
        ("1 1/2 liters vegetable broth", IngredientLine("vegetable broth", Decimal("1.50"), "l")),
        ("2 tbsp parsley, chopped (optional)",
         IngredientLine("parsley", Decimal("2"), "tbsp", "chopped", is_optional=True)),
        ("1 onion", IngredientLine("onion", Decimal("1"), "")),  # "onion" is not a unit
        # Russian units, decimal comma and markers
        ("200 г flour", IngredientLine("flour", Decimal("200"), "g")),
        ("0,5 кг potatoes, peeled", IngredientLine("potatoes", Decimal("0.50"), "kg", "peeled")),
        ("2 ст. л. parsley (по желанию)", IngredientLine("parsley", Decimal("2"), "tbsp", is_optional=True)),
        ("1 ч.л. sugar", IngredientLine("sugar", Decimal("1"), "tsp")),
        ("3 зубчика garlic, рубленый", IngredientLine("garlic", Decimal("3"), "clove", "рубленый")),
        ("salt по вкусу", IngredientLine("salt")),
    ],
)
def test_parse_ingredient_line(text, expected):
    assert parse_ingredient_line(text) == expected


def test_parse_ingredient_line_requires_a_name():
    with pytest.raises(ValueError):
        parse_ingredient_line("200 g")


# --- JSON adapter ----------------------------------------------------------------

JSON_RECIPE = {
    "title": "  Chocolate Cake ",
    "category": "Dessert",
    "description": "Rich cake.",
    "prep_time": "20",
    "cook_time": 35,
    "difficulty": "Medium",
    "ingredients": [
        {"name": "flour", "quantity": 200, "unit": "grams"},
        {"name": "milk", "quantity": "1/2", "unit": "cups"},
        {"name": "celery", "quantity": 2, "unit": "stalks", "note": "sliced"},
        {"name": "salt"},
        {"name": "berries", "quantity": 100, "unit": "g", "optional": True},
        "1 tsp vanilla extract",
    ],
    "steps": ["Mix.", "  ", "Bake."],
}


def test_json_adapter_is_a_recipe_source():
    assert isinstance(JsonRecipeAdapter([]), RecipeSource)


def test_json_adapter_translates_to_internal_format():
    [recipe] = JsonRecipeAdapter({"recipes": [JSON_RECIPE]}).get_recipes()

    assert recipe == RecipeData(
        title="Chocolate Cake",
        category_slug="desserts",
        description="Rich cake.",
        prep_time_minutes=20,
        cook_time_minutes=35,
        servings=None,
        difficulty="medium",
        ingredients=(
            IngredientLine("flour", Decimal("200"), "g"),
            IngredientLine("milk", Decimal("0.50"), "cup"),
            IngredientLine("celery", Decimal("2"), "", "stalks sliced"),  # unknown unit kept in note
            IngredientLine("salt"),
            IngredientLine("berries", Decimal("100"), "g", is_optional=True),
            IngredientLine("vanilla extract", Decimal("1"), "tsp"),
        ),
        steps=("Mix.", "Bake."),
    )


def test_json_adapter_accepts_bare_list():
    assert len(JsonRecipeAdapter([JSON_RECIPE]).get_recipes()) == 1


def test_json_adapter_skips_broken_records_and_reports_them():
    broken = {"title": "No category", "ingredients": []}
    adapter = JsonRecipeAdapter([JSON_RECIPE, broken, "not an object"])

    recipes = adapter.get_recipes()

    assert [r.title for r in recipes] == ["Chocolate Cake"]
    assert len(adapter.errors) == 2
    assert "No category" in adapter.errors[0] and "'category'" in adapter.errors[0]


@pytest.mark.parametrize("text", ["{not json", '{"items": []}', '"just a string"'])
def test_json_adapter_rejects_wrong_structure(text):
    with pytest.raises(AdapterError):
        JsonRecipeAdapter.from_text(text)


# --- CSV adapter ----------------------------------------------------------------------

def test_csv_adapter_translates_rows():
    text = CSV_HEADER + (
        'Lentil Soup,Soup,Warming.,10,30,,,"200 g red lentils; 1 onion, chopped; salt",'
        "Fry.|Simmer.|Serve.\n"
    )
    [recipe] = CsvRecipeAdapter(text).get_recipes()

    assert recipe.title == "Lentil Soup"
    assert recipe.category_slug == "soups"
    assert (recipe.prep_time_minutes, recipe.cook_time_minutes) == (10, 30)
    assert recipe.servings is None and recipe.difficulty is None
    assert recipe.ingredients == (
        IngredientLine("red lentils", Decimal("200"), "g"),
        IngredientLine("onion", Decimal("1"), "", "chopped"),
        IngredientLine("salt"),
    )
    assert recipe.steps == ("Fry.", "Simmer.", "Serve.")


def test_csv_adapter_handles_bom_and_header_case():
    text = "﻿Title,Category,Description,Ingredients,Steps\nToast,Breakfast,Simple.,1 slice bread,Toast it.\n"
    [recipe] = CsvRecipeAdapter(text).get_recipes()
    assert recipe.title == "Toast" and recipe.prep_time_minutes == 0


def test_csv_adapter_reports_bad_rows_with_line_numbers():
    text = CSV_HEADER + (
        "Good,Salad,Fresh.,5,0,2,easy,1 tomato,Slice.\n"
        ",Salad,No title.,5,0,2,easy,1 tomato,Slice.\n"
        "Bad time,Salad,Oops.,soon,0,2,easy,1 tomato,Slice.\n"
    )
    adapter = CsvRecipeAdapter(text)

    assert [r.title for r in adapter.get_recipes()] == ["Good"]
    assert adapter.errors == [
        "CSV line 3: title is empty",
        "CSV line 4: prep_time must be a whole number, got 'soon'",
    ]


def test_csv_adapter_requires_columns():
    with pytest.raises(AdapterError, match="ingredients"):
        CsvRecipeAdapter("title,category,description,steps\n")


def test_json_and_csv_produce_the_same_internal_recipe():
    """Both adapters satisfy the same Target interface with equal results."""
    json_doc = [{
        "title": "Toast", "category": "breakfast", "description": "Simple.",
        "prep_time": 2, "cook_time": 3,
        "ingredients": [{"name": "bread", "quantity": 1, "unit": "slice"}, {"name": "butter"}],
        "steps": ["Toast.", "Butter."],
    }]
    csv_text = CSV_HEADER + "Toast,Breakfast,Simple.,2,3,,,1 slice bread; butter,Toast.|Butter.\n"

    assert JsonRecipeAdapter(json_doc).get_recipes() == CsvRecipeAdapter(csv_text).get_recipes()


# --- file selection ----------------------------------------------------------------------

def test_adapter_for_file_picks_adapter_by_extension(tmp_path):
    json_file = tmp_path / "r.json"
    json_file.write_text(json.dumps([JSON_RECIPE]), encoding="utf-8")
    csv_file = tmp_path / "r.CSV"
    csv_file.write_text(CSV_HEADER, encoding="utf-8")

    assert isinstance(adapter_for_file(json_file), JsonRecipeAdapter)
    assert isinstance(adapter_for_file(csv_file), CsvRecipeAdapter)


def test_adapter_for_file_rejects_unknown_type_and_missing_file(tmp_path):
    with pytest.raises(AdapterError, match="Unsupported"):
        adapter_for_file(tmp_path / "recipes.xml")
    with pytest.raises(AdapterError, match="Cannot read"):
        adapter_for_file(tmp_path / "missing.json")


def test_adapter_for_file_enforces_size_limit(tmp_path, recipehub_settings):
    recipehub_settings(import_max_file_bytes=10)
    big = tmp_path / "big.csv"
    big.write_text(CSV_HEADER, encoding="utf-8")
    with pytest.raises(AdapterError, match="limit"):
        adapter_for_file(big)
