"""Application configuration service (Singleton pattern in use).

RecipeHub has a handful of tunable business settings: how many popular
recipes the home page shows, which ingredient-matching strategy is the
default, how many ingredients one search may contain, and so on.

``ConfigurationService`` reads them once from ``settings.RECIPEHUB``, checks
them, and serves them to every part of the application through one shared,
thread-safe instance::

    from apps.core.config import ConfigurationService

    limit = ConfigurationService().settings.popular_recipes_limit

Why a Singleton and not just ``django.conf.settings``?
    * defaults and validation are defined in one place, so a typo in
      ``settings.py`` fails loudly at startup instead of silently later;
    * values are exposed as a typed, read-only object;
    * every module gets the *same* object, and ``reload()`` refreshes it for
      all of them at once (used by tests that override settings).
"""

import threading
from dataclasses import dataclass, fields, replace

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured

from apps.core.patterns.singleton import SingletonMeta


@dataclass(frozen=True)
class AppSettings:
    """Read-only snapshot of RecipeHub business settings (with defaults)."""

    popular_recipes_limit: int = 8
    popular_cache_seconds: int = 300
    catalog_page_size: int = 12
    default_match_strategy: str = "best"
    assume_staples_available: bool = True
    partial_match_min_percent: int = 30
    max_search_ingredients: int = 20
    recommendation_limit: int = 30
    import_max_file_bytes: int = 2 * 1024 * 1024
    login_max_attempts: int = 5
    login_lockout_seconds: int = 15 * 60


class ConfigurationService(metaclass=SingletonMeta):
    """The single shared holder of :class:`AppSettings`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._settings = self._load()

    @property
    def settings(self) -> AppSettings:
        return self._settings

    def reload(self) -> AppSettings:
        """Re-read ``settings.RECIPEHUB`` (thread-safe)."""
        new_settings = self._load()
        with self._lock:
            self._settings = new_settings
        return new_settings

    @staticmethod
    def _load() -> AppSettings:
        overrides = dict(getattr(django_settings, "RECIPEHUB", {}) or {})
        known = {f.name: f for f in fields(AppSettings)}

        unknown = set(overrides) - set(known)
        if unknown:
            raise ImproperlyConfigured(f"Unknown RECIPEHUB setting(s): {', '.join(sorted(unknown))}")

        for name, value in overrides.items():
            expected = type(getattr(AppSettings, name))
            if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
                raise ImproperlyConfigured(
                    f"RECIPEHUB[{name!r}] must be {expected.__name__}, got {value!r}"
                )

        app_settings = replace(AppSettings(), **overrides)
        ConfigurationService._validate(app_settings)
        return app_settings

    @staticmethod
    def _validate(app_settings: AppSettings) -> None:
        positive = (
            "popular_recipes_limit", "catalog_page_size", "max_search_ingredients",
            "recommendation_limit", "import_max_file_bytes",
            "login_max_attempts", "login_lockout_seconds",
        )
        for name in positive:
            if getattr(app_settings, name) < 1:
                raise ImproperlyConfigured(f"RECIPEHUB[{name!r}] must be at least 1")
        if not 0 <= app_settings.partial_match_min_percent <= 100:
            raise ImproperlyConfigured("RECIPEHUB['partial_match_min_percent'] must be 0-100")
        if app_settings.popular_cache_seconds < 0:
            raise ImproperlyConfigured("RECIPEHUB['popular_cache_seconds'] must be >= 0")


def get_config() -> AppSettings:
    """Shortcut: ``get_config().popular_recipes_limit``."""
    return ConfigurationService().settings
