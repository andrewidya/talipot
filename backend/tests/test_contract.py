from pathlib import Path

import yaml

from app.main import app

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
        "/v1/collections",
        "/v1/collections/{collection_id}",
        "/v1/documents",
        "/v1/documents/{document_id}",
    }
    assert required_paths <= contract["paths"].keys()


def test_contract_bounds_sensitive_inputs_and_declares_failure_responses() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    schemas = contract["components"]["schemas"]
    responses = contract["components"]["responses"]

    assert schemas["LoginRequest"]["properties"]["password"]["maxLength"] == 256
    assert (
        schemas["AcceptInvitationRequest"]["properties"]["password"]["maxLength"] == 256
    )
    assert (
        schemas["CreateInvitationRequest"]["properties"]["acl_roles"]["maxItems"] == 64
    )
    assert schemas["MemberList"]["properties"]["items"]["maxItems"] == 100
    assert schemas["UploadDocumentRequest"]["properties"]["file"]["format"] == "binary"
    assert (
        schemas["UploadDocumentRequest"]["properties"]["metadata"]["maxLength"] == 8192
    )
    assert schemas["Document"]["properties"]["size_bytes"]["maximum"] == 26214400
    assert schemas["DocumentStatus"]["enum"] == [
        "queued",
        "processing",
        "ready",
        "failed",
    ]
    assert "IdempotencyKey" in contract["components"]["parameters"]
    assert "UnsupportedMediaType" in responses
    assert "InternalServerError" in responses
    assert "PayloadTooLarge" in responses

    for path_item in contract["paths"].values():
        for operation in path_item.values():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            assert "500" in operation["responses"]
            if "requestBody" in operation:
                assert "413" in operation["responses"]


def test_contract_marks_sensitive_responses_non_cacheable() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())

    session_response = contract["paths"]["/v1/auth/session"]["get"]["responses"]["200"]
    csrf_response = contract["paths"]["/v1/auth/csrf"]["get"]["responses"]["200"]
    invitation_response = contract["paths"]["/v1/invitations/{identifier}"]["get"][
        "responses"
    ]["200"]
    accept_response = contract["paths"]["/v1/invitations/{token}/accept"]["post"][
        "responses"
    ]["200"]

    assert session_response["headers"]["Cache-Control"]["schema"]["const"] == "no-store"
    assert csrf_response["headers"]["Cache-Control"]["schema"]["const"] == "no-store"
    assert invitation_response["headers"]["Cache-Control"]["$ref"].endswith("NoStore")
    assert invitation_response["headers"]["Referrer-Policy"]["$ref"].endswith(
        "ReferrerPolicy"
    )
    assert accept_response["headers"]["Cache-Control"]["$ref"].endswith("NoStore")


def test_content_contract_declares_mutation_security_and_upload_failures() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())

    collection_create = contract["paths"]["/v1/collections"]["post"]
    collection_update = contract["paths"]["/v1/collections/{collection_id}"]["patch"]
    document_upload = contract["paths"]["/v1/documents"]["post"]

    assert collection_create["security"] == [{"sessionCookie": []}]
    assert collection_update["security"] == [{"sessionCookie": []}]
    assert document_upload["security"] == [{"sessionCookie": []}]
    assert any(
        parameter["$ref"].endswith("CsrfToken")
        for parameter in collection_create["parameters"]
    )
    assert any(
        parameter["$ref"].endswith("IdempotencyKey")
        for parameter in document_upload["parameters"]
    )
    assert "202" in document_upload["responses"]
    assert "200" in document_upload["responses"]
    assert "415" in document_upload["responses"]


def test_runtime_content_openapi_matches_contract_operations() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    runtime = app.openapi()
    content_operations = [
        ("/v1/collections", "get"),
        ("/v1/collections", "post"),
        ("/v1/collections/{collection_id}", "get"),
        ("/v1/collections/{collection_id}", "patch"),
        ("/v1/collections/{collection_id}", "delete"),
        ("/v1/documents", "get"),
        ("/v1/documents", "post"),
        ("/v1/documents/{document_id}", "get"),
    ]

    for path, method in content_operations:
        expected = contract["paths"][path][method]
        actual = runtime["paths"][path][method]
        assert actual["operationId"] == expected["operationId"]
        assert set(actual["responses"]) == set(expected["responses"])

    assert (
        runtime["paths"]["/v1/documents"]["post"]["responses"]["413"]["content"]
        == contract["components"]["responses"]["PayloadTooLarge"]["content"]
    )
