"""Admin credentials, session tokens and the login throttle.

A token is an expiry stamp plus an HMAC keyed on the admin password, so a
restart needs no session store and changing the password signs every session
out. The password is the only credential, so failed guesses are counted per
caller.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from secrets import compare_digest

from . import config

MAX_FAILURES = 8
WINDOW_SECONDS = 15 * 60


class LoginThrottle:
    """Failed logins per caller inside a sliding window."""

    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = {}

    def _recent(self, caller: str) -> list[float]:
        now = time.monotonic()
        recent = [
            stamp
            for stamp in self._failures.get(caller, [])
            if now - stamp < self.window_seconds
        ]
        if recent:
            self._failures[caller] = recent
        else:
            self._failures.pop(caller, None)
        return recent

    def retry_after(self, caller: str) -> int | None:
        """Seconds until this caller may guess again, or None while it still may."""
        recent = self._recent(caller)
        if len(recent) < self.max_failures:
            return None
        return max(1, int(self.window_seconds - (time.monotonic() - recent[0])))

    def record_failure(self, caller: str) -> None:
        self._failures.setdefault(caller, []).append(time.monotonic())

    def clear(self, caller: str | None = None) -> None:
        if caller is None:
            self._failures.clear()
        else:
            self._failures.pop(caller, None)


throttle = LoginThrottle(MAX_FAILURES, WINDOW_SECONDS)


def token_key() -> bytes:
    return hashlib.sha256(f"idx-admin:{config.admin_password()}".encode()).digest()


def issue_token(ttl_seconds: int | None = None) -> tuple[str, int]:
    """Mint a token and return it with the moment it expires."""
    lifetime = config.ADMIN_TOKEN_HOURS * 3600 if ttl_seconds is None else ttl_seconds
    expires_at = int(time.time()) + lifetime
    signature = hmac.new(token_key(), str(expires_at).encode(), hashlib.sha256).hexdigest()
    return f"{expires_at}.{signature}", expires_at


def verify_token(token: str) -> bool:
    expires_part, _, _ = token.partition(".")
    try:
        expires_at = int(expires_part)
    except ValueError:
        return False
    if expires_at < int(time.time()):
        return False
    signature = hmac.new(token_key(), str(expires_at).encode(), hashlib.sha256).hexdigest()
    return compare_digest(token, f"{expires_at}.{signature}")


def credentials_match(username: str, password: str) -> bool:
    """Compare both fields in constant time, whatever the caller sent."""
    return compare_digest(username.encode(), config.admin_username().encode()) and compare_digest(
        password.encode(), config.admin_password().encode()
    )
