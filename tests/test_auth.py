"""Admin credentials, session tokens and the login throttle."""

from __future__ import annotations

import time

import pytest

from idx_signal import auth, config


def test_the_built_in_credentials_are_admin_over_admin():
    assert config.admin_username() == "admin"
    assert config.admin_password() == "admin"


def test_a_configured_credential_wins_over_the_built_in_one(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "pemilik")
    monkeypatch.setenv("ADMIN_PASSWORD", "sandi-uji-panjang")

    assert config.admin_username() == "pemilik"
    assert config.admin_password() == "sandi-uji-panjang"


def test_an_issued_token_verifies_and_carries_its_expiry():
    token, expires_at = auth.issue_token()

    assert auth.verify_token(token) is True
    assert expires_at > int(time.time())


def test_a_token_from_another_password_is_rejected(monkeypatch):
    token, _ = auth.issue_token()
    monkeypatch.setenv("ADMIN_PASSWORD", "sandi-lain")

    assert auth.verify_token(token) is False


def test_an_expired_token_is_rejected():
    token, _ = auth.issue_token(ttl_seconds=-1)

    assert auth.verify_token(token) is False


def test_a_token_whose_expiry_was_moved_forward_is_rejected():
    token, expires_at = auth.issue_token()
    _, _, signature = token.partition(".")

    assert auth.verify_token(f"{expires_at + 600}.{signature}") is False


def test_a_malformed_token_is_rejected():
    assert auth.verify_token("bukan-token") is False
    assert auth.verify_token("") is False


def test_the_throttle_blocks_the_caller_that_failed_too_often():
    throttle = auth.LoginThrottle(max_failures=3, window_seconds=900)
    for _ in range(3):
        throttle.record_failure("10.0.0.1")

    assert throttle.retry_after("10.0.0.1") is not None
    assert throttle.retry_after("10.0.0.2") is None


def test_a_caller_is_released_once_the_window_passes(monkeypatch):
    now = {"value": 1000.0}
    monkeypatch.setattr(auth.time, "monotonic", lambda: now["value"])
    throttle = auth.LoginThrottle(max_failures=2, window_seconds=60)
    throttle.record_failure("10.0.0.1")
    throttle.record_failure("10.0.0.1")
    assert throttle.retry_after("10.0.0.1") is not None

    now["value"] += 61

    assert throttle.retry_after("10.0.0.1") is None


def test_a_successful_login_clears_the_throttle():
    throttle = auth.LoginThrottle(max_failures=2, window_seconds=900)
    throttle.record_failure("10.0.0.1")
    throttle.record_failure("10.0.0.1")

    throttle.clear("10.0.0.1")

    assert throttle.retry_after("10.0.0.1") is None


@pytest.fixture(autouse=True)
def clean_throttle():
    auth.throttle.clear()
    yield
    auth.throttle.clear()
