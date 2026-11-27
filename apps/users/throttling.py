"""Protection against password guessing (brute-force login attempts).

Failed logins are counted per (client IP address, username) in Django's
cache. After ``login_max_attempts`` failures the combination is locked for
``login_lockout_seconds``; a successful login resets the counter. Both values
come from the ConfigurationService singleton.

Counting per IP *and* username means an attacker cannot lock a real user out
from everywhere, and one user mistyping their password does not affect others.

Note: the client IP is taken from REMOTE_ADDR. Behind a reverse proxy, that
proxy must be configured to pass the real address (not done in this project).
"""

import hashlib

from django.core.cache import cache

from apps.core.config import get_config


class LoginThrottle:
    def __init__(self, ip_address: str, username: str) -> None:
        identity = f"{ip_address}|{username.strip().lower()}"
        # Hash so that usernames never appear in cache keys and keys are always valid.
        self.key = "login-fail:" + hashlib.sha256(identity.encode()).hexdigest()
        self.config = get_config()

    @classmethod
    def for_request(cls, request) -> "LoginThrottle":
        return cls(request.META.get("REMOTE_ADDR", ""), request.POST.get("username", ""))

    @property
    def failures(self) -> int:
        return cache.get(self.key, 0)

    def is_locked(self) -> bool:
        return self.failures >= self.config.login_max_attempts

    def register_failure(self) -> None:
        # add() only creates the counter (with its expiry) if it does not exist yet.
        cache.add(self.key, 0, timeout=self.config.login_lockout_seconds)
        try:
            cache.incr(self.key)
        except ValueError:  # expired between add() and incr()
            cache.set(self.key, 1, timeout=self.config.login_lockout_seconds)

    def reset(self) -> None:
        cache.delete(self.key)

    @property
    def lockout_minutes(self) -> int:
        return max(1, self.config.login_lockout_seconds // 60)
