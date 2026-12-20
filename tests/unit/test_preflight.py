"""Regression tests for the startup checks that explain a broken self-hosted setup."""

import pytest

from app.core import preflight
from app.core.config import get_settings


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ('password authentication failed for user "ai"', "URL-encoded"),
        ("failed to resolve host 'db': Name or service not known", "host name cannot be resolved"),
        ('connection to server at "10.0.0.5", port 5432 failed: Connection refused', "running"),
        ("connection timeout expired", "firewall"),
        ('FATAL: database "ai" does not exist', "does not exist"),
        ('no pg_hba.conf entry for host "10.0.0.9"', "pg_hba.conf"),
    ],
)
def test_connection_errors_name_the_cause(message: str, expected: str) -> None:
    """Checks that each common connection failure gets its own fix, not a generic error.

    Args:
        message (str): Error text as libpq reports it.
        expected (str): Words the explanation must contain.
    """
    explanation = preflight.explain_connection_error(Exception(message))
    assert expected in explanation
    assert message in explanation


def test_http_url_with_secure_cookie_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checks that a setup where nobody could stay signed in stops the start.

    Args:
        monkeypatch (pytest.MonkeyPatch): Fixture to change the settings.
    """
    settings = get_settings()
    monkeypatch.setattr(settings, "secret_key", type(settings.secret_key)("k" * 40))
    monkeypatch.setattr(settings, "cookie_secure", True)
    monkeypatch.setattr(settings, "frontend_url", "http://10.0.0.5")
    levels = {result.name: result.level for result in preflight.check_config()}
    assert levels == {"Secret key": "ok", "Sign-in": "fail"}

    monkeypatch.setattr(settings, "frontend_url", "http://localhost")
    assert all(result.level == "ok" for result in preflight.check_config())
