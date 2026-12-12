from fastapi.testclient import TestClient

from apps.api.main import create_app
from apps.config import Settings


def test_system_endpoints() -> None:
    with TestClient(create_app(Settings())) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {
            "status": "ok",
            "service": "hiring-intelligence",
            "version": "0.1.0",
        }
        version = client.get("/version")
        assert version.status_code == 200
        assert version.json() == {"service": "hiring-intelligence", "version": "0.1.0"}
        assert (
            "access-control-allow-origin"
            not in client.get(
                "/health",
                headers={"Origin": "https://example.com"},
            ).headers
        )


def test_factory_lifecycle_and_errors() -> None:
    app = create_app(Settings(app_name="Integration test"))
    assert app.title == "Integration test"
    with TestClient(app) as client:
        assert app.state.started is True
        assert client.get("/missing").json() == {
            "error": {"status": 404, "message": "Request rejected"},
        }
    assert app.state.started is False
