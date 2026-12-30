import logging
from unittest.mock import Mock

from fastapi.testclient import TestClient

from talipot.api.deps import get_db
from talipot.core.logging import redact_path
from talipot.main import app, log_audit_failure


def test_invitation_tokens_are_redacted_from_paths() -> None:
    token = "secret-invitation-token"
    assert token not in redact_path(f"/v1/invitations/{token}")
    assert token not in redact_path(f"/v1/invitations/{token}/accept")
    assert (
        redact_path(f"/v1/invitations/{token}/accept")
        == "/v1/invitations/[REDACTED]/accept"
    )


def test_access_log_contains_no_invitation_token(caplog, db_session) -> None:
    token = "secret-invitation-token"
    caplog.set_level(logging.INFO, logger="talipot.access")
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            response = client.get(f"/v1/invitations/{token}")

        assert response.status_code == 404
        assert token not in caplog.text
    finally:
        app.dependency_overrides.clear()


def test_denial_audit_failure_is_logged_without_exception_details(monkeypatch) -> None:
    mock_logger = Mock()
    monkeypatch.setattr("talipot.main.logger", mock_logger)
    log_audit_failure("req-test")

    mock_logger.warning.assert_called_once_with(
        "authorization denial audit write failed request_id=%s", "req-test"
    )


def test_cors_allows_configured_frontend_origin() -> None:
    with TestClient(app) as client:
        response = client.get("/healthz", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_uvicorn_access_logger_is_disabled() -> None:
    assert logging.getLogger("uvicorn.access").disabled
