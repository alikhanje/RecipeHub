"""Find every translatable string in the project (a tiny stand-in for makemessages).

Django's ``makemessages`` needs GNU xgettext. This module finds the same
strings with regular expressions, which is enough for the patterns this
project uses:

* templates: ``{% translate "..." [context "..."] %}`` and
  ``{% blocktranslate [with a=b ...] %}text {{ a }}{% endblocktranslate %}``
* Python: ``_("...")``, ``gettext("...")``, ``gettext_lazy("...")`` and
  ``pgettext_lazy("context", "...")``, including implicitly concatenated
  string literals.

It is used by a test that checks the Russian catalog covers every string, so
a forgotten translation is caught automatically.
"""

import ast
import re
from pathlib import Path

_TRANSLATE = re.compile(r'{%\s*translate\s+"((?:[^"\\]|\\.)*)"(?:\s+context\s+"([^"]*)")?\s*%}')
_BLOCK = re.compile(r"{%\s*blocktranslate([^%]*)%}(.*?){%\s*endblocktranslate\s*%}", re.DOTALL)
_VARIABLE = re.compile(r"{{\s*(\w+)\s*}}")
_STRINGS = r'((?:"(?:[^"\\\n]|\\.)*"\s*)+)'
_GETTEXT = re.compile(r"(?<![\w.])(?:_|gettext|gettext_lazy)\(\s*" + _STRINGS + r"\)")
_PGETTEXT = re.compile(r'(?<![\w.])pgettext(?:_lazy)?\(\s*"([^"]*)"\s*,\s*' + _STRINGS + r"\)")


def _literal(source: str) -> str:
    """Join adjacent Python string literals: '"a " "b"' -> 'a b'."""
    return "".join(ast.literal_eval(part) for part in re.findall(r'"(?:[^"\\\n]|\\.)*"', source))


def template_messages(text: str) -> set[tuple[str | None, str]]:
    found: set[tuple[str | None, str]] = set()
    for msgid, context in _TRANSLATE.findall(text):
        found.add((context or None, msgid.replace('\\"', '"')))
    for _options, body in _BLOCK.findall(text):
        # Django escapes literal % and turns {{ var }} into %(var)s.
        found.add((None, _VARIABLE.sub(r"%(\1)s", body.replace("%", "%%"))))
    return found


def python_messages(text: str) -> set[tuple[str | None, str]]:
    found = {(None, _literal(m)) for m in _GETTEXT.findall(text)}
    found |= {(context, _literal(m)) for context, m in _PGETTEXT.findall(text)}
    return found


def project_messages(base_dir: Path) -> set[tuple[str | None, str]]:
    """All (context, msgid) pairs used in templates and Python code."""
    found: set[tuple[str | None, str]] = set()
    for folder in ("templates", "apps"):
        for path in (base_dir / folder).rglob("*"):
            if "migrations" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix == ".html":
                found |= template_messages(path.read_text(encoding="utf-8"))
            elif path.suffix == ".py" and path.name != "i18n_extract.py":
                found |= python_messages(path.read_text(encoding="utf-8"))
    return found
