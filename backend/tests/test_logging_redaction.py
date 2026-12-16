import logging

from fastapi.testclient import TestClient

from app.core.logging import redact_path
from app.main import app


def test_invitation_tokens_are_redacted_from_paths() -> None:
    token = "secret-invitation-token"
    assert token not in redact_path(f"/v1/invitations/{token}")
    assert token not in redact_path(f"/v1/invitations/{token}/accept")
    assert (
        redact_path(f"/v1/invitations/{token}/accept")
        == "/v1/invitations/[REDACTED]/accept"
    )


def test_access_log_contains_no_invitation_token(caplog) -> None:
    token = "secret-invitation-token"
    caplog.set_level(logging.INFO, logger="rag_brain.access")

    with TestClient(app) as client:
        response = client.get(f"/v1/invitations/{token}")

    assert response.status_code == 404
    assert token not in caplog.text


def test_cors_allows_configured_frontend_origin() -> None:
    with TestClient(app) as client:
        response = client.get("/healthz", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
