"""Singleton pattern (creational) - thread-safe implementation.

Problem:  some objects must exist exactly once per process (here: the
          application configuration). Creating several copies wastes work
          and, worse, lets copies drift apart.
Solution: the class itself controls instantiation. Every call to
          ``MyClass()`` returns the same object.

Thread safety: Django may serve requests from several threads. Without a
lock, two threads calling ``MyClass()`` at the same moment could both see
"no instance yet" and create two objects. ``SingletonMeta`` uses
*double-checked locking*:

    1. check without the lock (fast path, used by every call after the first);
    2. if no instance exists, take the lock and check again, because another
       thread may have created it while we were waiting for the lock.
"""

import threading
from typing import Any


class SingletonMeta(type):
    """Metaclass that turns any class using it into a thread-safe singleton.

    Usage::

        class ConfigurationService(metaclass=SingletonMeta):
            ...

        ConfigurationService() is ConfigurationService()  # True
    """

    _instances: dict[type, Any] = {}
    _lock = threading.Lock()

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        instance = cls._instances.get(cls)
        if instance is None:  # 1st check - no locking cost once created
            with cls._lock:
                instance = cls._instances.get(cls)
                if instance is None:  # 2nd check - inside the lock
                    instance = super().__call__(*args, **kwargs)
                    cls._instances[cls] = instance
        return instance
