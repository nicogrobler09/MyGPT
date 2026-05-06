"""Basic smoke tests for application startup and health endpoints."""

from fastapi.testclient import TestClient

from backend.app import app


def test_app_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health/app")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["app_name"] == "MyGPT"
