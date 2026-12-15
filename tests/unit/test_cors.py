"""Regression tests for the CORS boundary: only the app's own origin may use the user's cookies."""

from fastapi.testclient import TestClient

from app.main import cors_origins


def test_cors_origins_keep_only_the_app_origin() -> None:
    """Checks that production allows the public app origin alone, without a wildcard."""
    assert cors_origins("https://ai.example.com/some/path", "production") == [
        "https://ai.example.com"
    ]
    assert cors_origins("http://localhost:3000", "development") == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_foreign_origin_is_not_reflected(api_client: TestClient) -> None:
    """Checks that another site cannot read API answers sent with the user's refresh cookie.

    Args:
        api_client (TestClient): Test client of the application.
    """
    response = api_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://evil.example", "Cookie": "refresh_token=x"},
    )
    assert response.headers.get("access-control-allow-origin") != "https://evil.example"
    assert "*" not in response.headers.get("access-control-allow-origin", "")
