"""Russian interface: the .po compiler, the string extractor and the catalog itself (no database)."""

import gettext
import io
import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from apps.core.i18n_extract import project_messages, python_messages, template_messages
from apps.core.translations import PoSyntaxError, build_mo, compile_po_file, parse_po

pytestmark = pytest.mark.unit

RU_PO = Path(settings.BASE_DIR) / "locale" / "ru" / "LC_MESSAGES" / "django.po"
RU_MO = RU_PO.with_suffix(".mo")
PLACEHOLDER = re.compile(r"%\([a-z_]+\)[sr]|%%")

SAMPLE_PO = r'''
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\n"

# a comment
msgid "Recipes"
msgstr "Рецепты"

msgctxt "unit"
msgid "g"
msgstr "г"

msgid "Line one\n"
"line two"
msgstr "Строка один\n"
"строка два"

#, fuzzy
msgid "Draft"
msgstr "Черновик"

msgid "Untranslated"
msgstr ""
'''


def load(messages: dict[str, str]) -> gettext.GNUTranslations:
    return gettext.GNUTranslations(io.BytesIO(build_mo(messages)))


# --- .po parser and .mo writer ------------------------------------------------------

def test_parse_po_reads_entries_contexts_and_multiline_strings():
    messages = parse_po(SAMPLE_PO)
    assert messages["Recipes"] == "Рецепты"
    assert messages["unit\x04g"] == "г"
    assert messages["Line one\nline two"] == "Строка один\nстрока два"


def test_parse_po_skips_fuzzy_and_untranslated_entries():
    messages = parse_po(SAMPLE_PO)
    assert "Draft" not in messages
    assert "Untranslated" not in messages
    assert "charset=UTF-8" in messages[""]  # the header is kept


def test_parse_po_rejects_broken_lines():
    with pytest.raises(PoSyntaxError, match="line 2"):
        parse_po('msgid "ok"\nnonsense here\n')
    with pytest.raises(PoSyntaxError):
        parse_po("msgid unquoted\n")


def test_built_mo_is_readable_by_python_gettext():
    translations = load(parse_po(SAMPLE_PO))
    assert translations.gettext("Recipes") == "Рецепты"
    assert translations.pgettext("unit", "g") == "г"
    assert translations.gettext("Line one\nline two") == "Строка один\nстрока два"
    assert translations.gettext("Draft") == "Draft"  # fuzzy -> falls back to the original


def test_build_mo_with_no_messages_is_still_valid():
    assert load({}).gettext("anything") == "anything"


def test_parse_po_accepts_entries_without_blank_lines_between_them():
    messages = parse_po('msgid "A"\nmsgstr "А"\nmsgid "B"\nmsgstr "Б"\n')
    assert messages == {"A": "А", "B": "Б"}


def test_compile_po_file_writes_mo_next_to_the_po(tmp_path):
    po = tmp_path / "django.po"
    po.write_text(SAMPLE_PO, encoding="utf-8")
    mo = compile_po_file(po)
    assert mo == tmp_path / "django.mo"
    assert gettext.GNUTranslations(io.BytesIO(mo.read_bytes())).gettext("Recipes") == "Рецепты"


def test_compiletranslations_command(tmp_path, settings):
    folder = tmp_path / "ru" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    (folder / "django.po").write_text(SAMPLE_PO, encoding="utf-8")
    settings.LOCALE_PATHS = [tmp_path]
    out = io.StringIO()
    call_command("compiletranslations", stdout=out)
    assert (folder / "django.mo").exists()
    assert "Compiled" in out.getvalue()


def test_compiletranslations_command_reports_problems(tmp_path, settings):
    settings.LOCALE_PATHS = [tmp_path]
    with pytest.raises(CommandError, match="No .po files"):
        call_command("compiletranslations")
    folder = tmp_path / "ru" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    (folder / "django.po").write_text("broken\n", encoding="utf-8")
    with pytest.raises(CommandError, match="line 1"):
        call_command("compiletranslations")


# --- extractor -------------------------------------------------------------------------

def test_template_messages_finds_translate_and_blocktranslate():
    found = template_messages(
        '{% translate "Hello" %} {% translate "g" context "unit" %} '
        "{% blocktranslate with n=x %}Found {{ n }} at 100%{% endblocktranslate %}"
    )
    assert found == {(None, "Hello"), ("unit", "g"), (None, "Found %(n)s at 100%%")}


def test_python_messages_finds_gettext_calls_and_joins_literals():
    found = python_messages(
        'a = _("One")\nb = gettext("Two " "parts")\nc = pgettext_lazy("unit", "kg")\n'
        'd = obj._("not this")\ne = my_gettext("nor this")\n'
    )
    assert found == {(None, "One"), (None, "Two parts"), ("unit", "kg")}


# --- the Russian catalog ------------------------------------------------------------

@pytest.fixture(scope="module")
def ru_catalog():
    return parse_po(RU_PO.read_text(encoding="utf-8"))


def _key(context, msgid):
    return f"{context}\x04{msgid}" if context else msgid


def test_every_interface_string_has_a_russian_translation(ru_catalog):
    used = project_messages(Path(settings.BASE_DIR))
    missing = sorted(msgid for context, msgid in used if not ru_catalog.get(_key(context, msgid)))
    assert not missing, f"add these to {RU_PO.name}: {missing}"


def test_translations_keep_every_placeholder(ru_catalog):
    for key, translation in ru_catalog.items():
        msgid = key.split("\x04")[-1]
        assert sorted(PLACEHOLDER.findall(translation)) == sorted(PLACEHOLDER.findall(msgid)), msgid


def test_category_descriptions_from_the_sample_data_are_translated(ru_catalog):
    data = json.loads((Path(settings.BASE_DIR) / "data" / "sample_recipes.json").read_text(encoding="utf-8"))
    for category in data["categories"]:
        assert ru_catalog.get(category["name"]), category["name"]
        assert ru_catalog.get(category["description"]), category["description"]


def test_committed_mo_file_matches_the_po_file(ru_catalog):
    assert RU_MO.read_bytes() == build_mo(ru_catalog), "run: python manage.py compiletranslations"
