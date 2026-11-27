"""Load the sample categories, recipes, users and reviews into the database.

Usage:
    python manage.py seed_data
    python manage.py seed_data --file path/to/other.json

How the design patterns are involved:
    * recipes are read by the JSON **Adapter** and created through the
      category **Factory Method** (via RecipeImportService);
    * sample ratings are submitted through ReviewService, whose
      **Observer**s recalculate each recipe's average rating.

The command is idempotent: existing recipes are skipped, and reviews are only
added to recipes created in this run. Existing recipes without a picture get
the ``image_url`` from the data file, so new photos can be added later. Sample reviewers get an *unusable*
password, so nobody can log in as them.
"""

import json
import logging
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.ingredients.repositories import IngredientRepository
from apps.recipes.adapters import AdapterError, JsonRecipeAdapter
from apps.recipes.models import Category
from apps.recipes.repositories import RecipeRepository
from apps.recipes.services import RecipeImportService
from apps.reviews.services import ReviewService

DEFAULT_FILE = Path(settings.BASE_DIR) / "data" / "sample_recipes.json"


class Command(BaseCommand):
    help = "Load sample categories, recipes, users and reviews."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="JSON file to load.")

    def handle(self, *args, **options):
        path: Path = options["file"]
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            source = JsonRecipeAdapter(document)
        except (OSError, json.JSONDecodeError, AdapterError) as exc:
            raise CommandError(f"Cannot read {path}: {exc}") from exc

        with transaction.atomic():
            self._load_categories(document.get("categories", []))
            report = RecipeImportService().import_from(source)
            IngredientRepository().mark_as_staples(document.get("staples", []))
            users = self._load_users(document.get("sample_users", []))
            # The audit-log observer writes one line per rating; that is useful
            # on the live site but just noise here (shown with -v 2).
            audit_logger = logging.getLogger("apps.reviews.observers")
            previous_level = audit_logger.level
            if options["verbosity"] < 2:
                audit_logger.setLevel(logging.WARNING)
            try:
                self._add_sample_reviews(document, set(report.created), users)
            finally:
                audit_logger.setLevel(previous_level)
            images_added = self._backfill_images(source, set(report.skipped))

        for error in report.errors:
            self.stderr.write(self.style.WARNING(error))
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {report.summary}; {images_added} image URL(s) added to "
                f"existing recipes. {RecipeRepository().count()} recipes in the database."
            )
        )

    def _backfill_images(self, source: JsonRecipeAdapter, existing_titles: set[str]) -> int:
        """Give already-seeded recipes the image URL from the data file (never overwrites)."""
        recipes = RecipeRepository()
        return sum(
            recipes.fill_missing_image_url(data.title, data.image_url)
            for data in source.get_recipes()
            if data.image_url and data.title in existing_titles
        )

    def _load_categories(self, items: list[dict]) -> None:
        for item in items:
            Category.objects.update_or_create(
                slug=item["slug"],
                defaults={
                    "name": item["name"],
                    "description": item.get("description", ""),
                    "display_order": item.get("display_order", 0),
                },
            )

    def _load_users(self, usernames: list[str]) -> list:
        user_model = get_user_model()
        users = []
        for username in usernames:
            user, created = user_model.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.com"}
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
            users.append(user)
        return users

    def _add_sample_reviews(self, document: dict, new_titles: set[str], users: list) -> None:
        """Submit deterministic sample ratings for recipes created in this run."""
        if not users:
            return
        comments = document.get("review_comments", {})
        recipes = RecipeRepository()
        reviews = ReviewService()
        for item in document.get("recipes", []):
            if item["title"] not in new_titles:
                continue
            recipe = recipes.get_queryset().get(title=item["title"])
            for index, rating in enumerate(item.get("sample_ratings", [])[: len(users)]):
                pool = comments.get(str(rating)) or [""]
                reviews.submit_review(users[index], recipe, rating, pool[index % len(pool)])
