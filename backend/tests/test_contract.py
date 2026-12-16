from pathlib import Path

import yaml

CONTRACT_PATH = Path(__file__).parents[2] / "contracts" / "openapi.yaml"


def test_phase_one_contract_exposes_required_surface() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())

    assert contract["openapi"] == "3.1.0"
    assert "sessionCookie" in contract["components"]["securitySchemes"]
    assert "ErrorEnvelope" in contract["components"]["schemas"]

    required_paths = {
        "/healthz",
        "/readyz",
        "/v1/auth/login",
        "/v1/auth/logout",
        "/v1/auth/session",
        "/v1/auth/csrf",
        "/v1/invitations",
        "/v1/invitations/{identifier}",
        "/v1/invitations/{token}/accept",
        "/v1/workspace",
        "/v1/members",
        "/v1/members/{user_id}",
        "/v1/acl-labels",
        "/v1/audit-events",
    }
    assert required_paths <= contract["paths"].keys()
