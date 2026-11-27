"""Singleton pattern: SingletonMeta and ConfigurationService."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.config import AppSettings, ConfigurationService, get_config
from apps.core.patterns.singleton import SingletonMeta

pytestmark = pytest.mark.unit


def test_configuration_service_returns_same_instance():
    assert ConfigurationService() is ConfigurationService()


def test_singleton_is_thread_safe_under_concurrent_first_access():
    """Many threads hit the class at once; the constructor must run exactly once."""
    init_calls = []

    class SlowResource(metaclass=SingletonMeta):
        def __init__(self):
            init_calls.append(threading.get_ident())
            time.sleep(0.05)  # widen the race window

    barrier = threading.Barrier(16)

    def create():
        barrier.wait()  # release all threads at the same moment
        return SlowResource()

    with ThreadPoolExecutor(max_workers=16) as pool:
        instances = list(pool.map(lambda _: create(), range(16)))

    assert len(init_calls) == 1
    assert all(instance is instances[0] for instance in instances)


def test_each_singleton_class_has_its_own_instance():
    class A(metaclass=SingletonMeta):
        pass

    class B(metaclass=SingletonMeta):
        pass

    assert A() is A()
    assert A() is not B()


def test_defaults_are_used_without_overrides(recipehub_settings):
    assert recipehub_settings() == AppSettings()
    assert get_config().default_match_strategy == "best"


def test_reload_applies_overrides_to_the_shared_instance(recipehub_settings):
    service = ConfigurationService()
    recipehub_settings(popular_recipes_limit=3, default_match_strategy="exact")

    assert service.settings.popular_recipes_limit == 3
    assert ConfigurationService().settings.default_match_strategy == "exact"


def test_settings_are_read_only():
    with pytest.raises(AttributeError):
        get_config().popular_recipes_limit = 100  # frozen dataclass


@pytest.mark.parametrize(
    "overrides",
    [
        {"not_a_setting": 1},
        {"popular_recipes_limit": "8"},  # wrong type
        {"popular_recipes_limit": True},  # bool is not accepted as int
        {"catalog_page_size": 0},
        {"partial_match_min_percent": 150},
    ],
)
def test_invalid_configuration_is_rejected(recipehub_settings, overrides):
    with pytest.raises(ImproperlyConfigured):
        recipehub_settings(**overrides)
