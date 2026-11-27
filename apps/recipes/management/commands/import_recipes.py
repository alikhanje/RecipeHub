"""Import recipes from a JSON or CSV file.

Usage:
    python manage.py import_recipes data/examples/recipes_import.csv
    python manage.py import_recipes my_export.json

The file type is detected from the extension and the matching Adapter
translates the file into the internal format; each recipe is then created by
its category's Factory. Recipes whose title already exists are skipped.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.recipes.adapters import AdapterError, adapter_for_file
from apps.recipes.services import RecipeImportService


class Command(BaseCommand):
    help = "Import recipes from a .json or .csv file."

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path, help="Path to a .json or .csv file.")

    def handle(self, *args, **options):
        try:
            source = adapter_for_file(options["path"])
        except AdapterError as exc:
            raise CommandError(str(exc)) from exc

        report = RecipeImportService().import_from(source)

        for title in report.created:
            self.stdout.write(f"  + {title}")
        for title in report.skipped:
            self.stdout.write(f"  = {title} (already exists)")
        for error in report.errors:
            self.stderr.write(self.style.WARNING(f"  ! {error}"))

        style = self.style.SUCCESS if not report.errors else self.style.WARNING
        self.stdout.write(style(f"Import finished: {report.summary}."))
