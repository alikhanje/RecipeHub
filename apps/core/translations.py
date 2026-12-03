"""Minimal .po -> .mo compiler (no GNU gettext needed).

Django reads translations from compiled ``.mo`` files. Django's own
``compilemessages`` command needs the GNU gettext tools, which are often
missing on Windows. The .mo format is simple (a header, two tables of string
offsets and the strings themselves), so RecipeHub compiles its catalogs with
this small module instead; see ``python manage.py compiletranslations``.

Supported .po features: ``msgctxt``, ``msgid``, ``msgstr``, multi-line
strings, comments and the ``#, fuzzy`` flag (fuzzy entries are skipped, like
GNU msgfmt does). Plural forms are not used by this project.
"""

import ast
import struct
from pathlib import Path


class PoSyntaxError(ValueError):
    pass


def parse_po(text: str) -> dict[str, str]:
    """Return ``{msgid: msgstr}`` (with ``msgctxt\\x04msgid`` keys for contexts)."""
    messages: dict[str, str] = {}
    entry: dict[str, str] = {}
    current: str | None = None
    fuzzy = False

    def finish():
        nonlocal entry, fuzzy, current
        if "msgid" in entry:
            key = entry["msgid"]
            if "msgctxt" in entry:
                key = f"{entry['msgctxt']}\x04{key}"
            # The header (empty msgid) is always kept; fuzzy entries are skipped.
            if (not fuzzy or key == "") and (entry.get("msgstr") or key == ""):
                messages[key] = entry.get("msgstr", "")
        entry, fuzzy, current = {}, False, None

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            finish()
            continue
        if line.startswith("#,") and "fuzzy" in line:
            fuzzy = True
            continue
        if line.startswith("#"):
            continue
        keyword, _, rest = line.partition(" ")
        if keyword in ("msgctxt", "msgid", "msgstr"):
            if keyword in ("msgctxt", "msgid") and "msgid" in entry and "msgstr" in entry:
                finish()  # a new entry started without a blank line
            current = keyword
            entry[current] = _unquote(rest, number)
        elif line.startswith('"') and current:
            entry[current] += _unquote(line, number)
        else:
            raise PoSyntaxError(f"line {number}: cannot parse {raw!r}")
    finish()
    return messages


def _unquote(token: str, number: int) -> str:
    token = token.strip()
    if not (token.startswith('"') and token.endswith('"')):
        raise PoSyntaxError(f"line {number}: expected a quoted string, got {token!r}")
    # A .po string literal uses C escapes, which match Python's for \n \t \" \\.
    return ast.literal_eval(token)


def build_mo(messages: dict[str, str]) -> bytes:
    """Serialize messages into the GNU .mo binary format (little-endian)."""
    keys = sorted(messages)  # the format requires sorted original strings
    ids = [k.encode("utf-8") for k in keys]
    strs = [messages[k].encode("utf-8") for k in keys]

    count = len(keys)
    header_size = 7 * 4
    originals_table = header_size
    translations_table = originals_table + count * 8
    data_start = translations_table + count * 8

    offsets_ids, offsets_strs, data = [], [], b""
    for value in ids:
        offsets_ids.append((len(value), data_start + len(data)))
        data += value + b"\0"
    for value in strs:
        offsets_strs.append((len(value), data_start + len(data)))
        data += value + b"\0"

    output = struct.pack(
        "<7I",
        0x950412DE,          # magic number
        0,                   # file format revision
        count,               # number of strings
        originals_table,     # offset of the table with original strings
        translations_table,  # offset of the table with translations
        0, 0,                # no hash table
    )
    for length, offset in offsets_ids + offsets_strs:
        output += struct.pack("<2I", length, offset)
    return output + data


def compile_po_file(po_path: Path) -> Path:
    """Compile ``django.po`` next to itself into ``django.mo``; returns the .mo path."""
    messages = parse_po(po_path.read_text(encoding="utf-8"))
    mo_path = po_path.with_suffix(".mo")
    mo_path.write_bytes(build_mo(messages))
    return mo_path
