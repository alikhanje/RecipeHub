"""Compile every locale/<lang>/LC_MESSAGES/django.po into django.mo.

Usage:
    python manage.py compiletranslations

Works without the GNU gettext tools (see apps/core/translations.py).
Run it after editing a .po file; the compiled .mo files are committed so
that nobody else needs to run it.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.translations import PoSyntaxError, compile_po_file


class Command(BaseCommand):
    help = "Compile .po translation files into .mo files (no gettext needed)."

    def handle(self, *args, **options):
        po_files = sorted(
            po for locale_dir in settings.LOCALE_PATHS
            for po in Path(locale_dir).glob("*/LC_MESSAGES/*.po")
        )
        if not po_files:
            raise CommandError("No .po files found in LOCALE_PATHS.")
        for po in po_files:
            try:
                mo = compile_po_file(po)
            except PoSyntaxError as exc:
                raise CommandError(f"{po}: {exc}") from exc
            self.stdout.write(self.style.SUCCESS(f"Compiled {mo}"))
