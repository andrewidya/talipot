from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from talipot.api.deps import get_db
from talipot.main import app


def test_health_and_readiness(db_session) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            assert client.get("/healthz").json() == {"status": "ok"}
            assert client.get("/readyz").json() == {"status": "ready"}
    finally:
        app.dependency_overrides.clear()


def test_readiness_returns_service_unavailable_when_database_fails() -> None:
    class BrokenSession:
        def execute(self, _statement):
            raise OperationalError("select 1", {}, RuntimeError("offline"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        with TestClient(app) as client:
            response = client.get("/readyz")
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "service_unavailable"
    finally:
        app.dependency_overrides.clear()
