from pathlib import Path

import yaml

from talipot.main import app

CONTRACT_PATH = Path(__file__).parents[2] / "contracts" / "openapi.yaml"


def test_phase_one_contract_exposes_required_surface() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())

    assert contract["openapi"] == "3.1.0"
    assert "sessionCookie" in contract["components"]["securitySchemes"]
    assert "bearerApiKey" in contract["components"]["securitySchemes"]
    assert "ErrorEnvelope" in contract["components"]["schemas"]

    required_paths = {
        "/healthz",
        "/readyz",
        "/v1/auth/login",
        "/v1/auth/logout",
        "/v1/auth/session",
        "/v1/auth/csrf",
        "/v1/auth/password",
        "/v1/password-reset/confirm",
        "/v1/invitations",
        "/v1/invitations/{identifier}",
        "/v1/invitations/{token}/accept",
        "/v1/workspace",
        "/v1/members",
        "/v1/members/{user_id}",
        "/v1/members/{user_id}/password-reset",
        "/v1/acl-labels",
        "/v1/audit-events",
        "/v1/collections",
        "/v1/collections/{collection_id}",
        "/v1/documents",
        "/v1/documents/{document_id}",
        "/v1/search",
    }
    assert required_paths <= contract["paths"].keys()


def test_contract_bounds_sensitive_inputs_and_declares_failure_responses() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    schemas = contract["components"]["schemas"]
    responses = contract["components"]["responses"]

    assert schemas["LoginRequest"]["properties"]["password"]["maxLength"] == 256
    assert (
        schemas["PasswordChangeRequest"]["properties"]["current_password"]["maxLength"]
        == 256
    )
    assert (
        schemas["PasswordChangeRequest"]["properties"]["new_password"]["minLength"]
        == 12
    )
    assert (
        schemas["PasswordResetConfirmationRequest"]["properties"]["token"]["maxLength"]
        == 256
    )
    assert "InvalidResetLink" in responses
    assert contract["paths"]["/v1/auth/password"]["post"]["security"] == [
        {"sessionCookie": []}
    ]
    assert contract["paths"]["/v1/password-reset/confirm"]["post"]["security"] == []
    assert contract["paths"]["/v1/members/{user_id}/password-reset"]["post"][
        "security"
    ] == [{"sessionCookie": []}]
    assert contract["paths"]["/v1/invitations/{identifier}"]["post"]["security"] == [
        {"sessionCookie": []}
    ]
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
    schemas = contract["components"]["schemas"]

    session_response = contract["paths"]["/v1/auth/session"]["get"]["responses"]["200"]
    csrf_operation = contract["paths"]["/v1/auth/csrf"]["get"]
    csrf_response = csrf_operation["responses"]["200"]
    invitation_response = contract["paths"]["/v1/invitations/{identifier}"]["get"][
        "responses"
    ]["200"]
    accept_response = contract["paths"]["/v1/invitations/{token}/accept"]["post"][
        "responses"
    ]["200"]

    assert session_response["headers"]["Cache-Control"]["schema"]["const"] == "no-store"
    assert csrf_response["headers"]["Cache-Control"]["schema"]["const"] == "no-store"
    assert csrf_operation["security"] == [{"sessionCookie": []}]
    assert "same token" in csrf_operation["description"]
    assert "SESSION_SECRET" in csrf_operation["description"]
    assert "does not revoke the session" in csrf_operation["description"]
    assert invitation_response["headers"]["Cache-Control"]["$ref"].endswith("NoStore")
    assert invitation_response["headers"]["Referrer-Policy"]["$ref"].endswith(
        "ReferrerPolicy"
    )
    assert accept_response["headers"]["Cache-Control"]["$ref"].endswith("NoStore")
    assert schemas["AcceptInvitationRequest"]["required"] == [
        "flow",
        "email",
        "password",
    ]
    assert schemas["AcceptInvitationRequest"]["properties"]["flow"]["enum"] == [
        "create_account",
        "existing_account",
    ]
    assert "account_exists" not in schemas["InvitationPreview"]["properties"]
    for path, method in (
        ("/v1/auth/password", "post"),
        ("/v1/password-reset/confirm", "post"),
        ("/v1/members/{user_id}/password-reset", "post"),
        ("/v1/invitations/{identifier}", "post"),
    ):
        operation = contract["paths"][path][method]
        response_status = (
            "200" if path.startswith(("/v1/members", "/v1/invitations")) else "204"
        )
        assert operation["responses"][response_status]["headers"]["Cache-Control"]


def test_phase_six_contract_declares_role_scoped_observability_and_settings() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    paths = contract["paths"]
    schemas = contract["components"]["schemas"]

    summary = paths["/v1/observability/summary"]["get"]
    assert summary["operationId"] == "getObservabilitySummary"
    assert summary["security"] == [{"sessionCookie": []}]
    assert summary["parameters"][0]["schema"]["$ref"].endswith("/ObservabilityWindow")
    assert summary["responses"]["200"]["headers"]["Cache-Control"]["$ref"].endswith(
        "NoStore"
    )

    window = schemas["ObservabilityWindow"]
    assert window["enum"] == ["1h", "24h", "7d", "30d"]
    assert window["default"] == "24h"
    assert schemas["UpdateWorkspaceSettingsRequest"]["additionalProperties"] is False
    assert schemas["WorkspaceSettings"]["additionalProperties"] is False

    settings = paths["/v1/workspace/settings"]
    assert settings["get"]["security"] == [{"sessionCookie": []}]
    assert settings["patch"]["security"] == [{"sessionCookie": []}]
    assert any(
        parameter["$ref"].endswith("CsrfToken")
        for parameter in settings["patch"]["parameters"]
    )
    assert "deployment" in schemas["WorkspaceSettings"]["properties"]
    assert "secret" not in schemas["WorkspaceDeploymentSettings"]["properties"]


def test_worker_runtime_contract_declares_bounded_role_and_cleanup_health() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    schemas = contract["components"]["schemas"]

    ingestion = schemas["OperationalIngestion"]["allOf"][1]["properties"]
    assert ingestion["cleanup_pending_count"]["type"] == ["integer", "null"]
    assert ingestion["cleanup_failed_count"]["type"] == ["integer", "null"]
    assert ingestion["oldest_cleanup_at"]["format"] == "date-time"

    worker = schemas["WorkerStatus"]
    assert {
        "worker_id",
        "role",
        "status",
        "started_at",
        "last_heartbeat_at",
        "capacity",
        "stale",
        "restart_count",
    } <= set(worker["required"])
    assert worker["properties"]["role"]["enum"] == [
        "ingestion",
        "document_cleanup",
    ]
    assert worker["properties"]["restart_count"]["maximum"] == 1_000_000
    assert worker["properties"]["last_failure_code"]["maxLength"] == 64
    assert worker["properties"]["last_failure_at"]["format"] == "date-time"
    assert "storage_key" not in worker["properties"]


def test_phase_six_audit_filters_are_bounded() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    parameters = contract["paths"]["/v1/audit-events"]["get"]["parameters"]
    by_name = {
        parameter["name"]: parameter for parameter in parameters if "name" in parameter
    }

    assert by_name["actor"]["schema"]["maxLength"] == 255
    assert by_name["action"]["schema"]["maxLength"] == 120
    assert by_name["result"]["schema"]["maxLength"] == 32
    assert by_name["resource_type"]["schema"]["maxLength"] == 80
    assert contract["components"]["parameters"]["Cursor"]["schema"]["maxLength"] == 512


def test_phase_four_search_contract_is_bounded_and_redacted() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    operation = contract["paths"]["/v1/search"]["post"]
    schemas = contract["components"]["schemas"]

    assert operation["operationId"] == "searchContent"
    assert operation["security"] == [{"sessionCookie": []}, {"bearerApiKey": []}]
    assert set(operation["responses"]) >= {
        "200",
        "401",
        "403",
        "404",
        "422",
        "429",
        "500",
        "503",
    }
    assert operation["responses"]["200"]["headers"]["Cache-Control"]["$ref"].endswith(
        "NoStore"
    )

    request = schemas["SearchRequest"]
    assert request["properties"]["query"]["minLength"] == 1
    assert request["properties"]["query"]["maxLength"] == 2000
    assert request["properties"]["collection_ids"]["maxItems"] == 20
    assert request["properties"]["collection_ids"]["uniqueItems"] is True
    assert request["properties"]["top_k"]["default"] == 8
    assert request["properties"]["top_k"]["maximum"] == 50
    assert request["properties"]["rerank"]["default"] is False

    result = schemas["SearchResult"]
    assert {
        "content",
        "citation",
        "allowed_roles",
        "final_score",
        "vector_score",
        "keyword_score",
        "rrf_score",
        "rerank_score",
    } <= set(result["required"])
    assert result["properties"]["citation"]["pattern"].startswith("^document:")
    assert result["properties"]["final_score"]["maximum"] == 1
    assert result["properties"]["rerank_score"]["maximum"] == 1
    assert "embedding" not in result["properties"]
    assert "embedding_vector" not in result["properties"]


def test_content_contract_declares_mutation_security_and_upload_failures() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())

    collection_create = contract["paths"]["/v1/collections"]["post"]
    collection_update = contract["paths"]["/v1/collections/{collection_id}"]["patch"]
    document_upload = contract["paths"]["/v1/documents"]["post"]

    assert collection_create["security"] == [{"sessionCookie": []}]
    assert collection_update["security"] == [{"sessionCookie": []}]
    assert document_upload["security"] == [
        {"sessionCookie": []},
        {"bearerApiKey": []},
    ]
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


def test_document_delete_contract_is_session_and_csrf_protected() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    operation = contract["paths"]["/v1/documents/{document_id}"]["delete"]

    assert operation["operationId"] == "deleteDocument"
    assert operation["security"] == [{"sessionCookie": []}]
    assert {parameter["$ref"] for parameter in operation["parameters"]} == {
        "#/components/parameters/DocumentId",
        "#/components/parameters/CsrfToken",
    }
    assert set(operation["responses"]) == {
        "204",
        "401",
        "403",
        "404",
        "422",
        "429",
        "500",
    }
    assert operation["responses"]["429"]["$ref"] == "#/components/responses/RateLimited"
    assert (
        "Retry-After" in contract["components"]["responses"]["RateLimited"]["headers"]
    )
    runtime = app.openapi()["paths"]["/v1/documents/{document_id}"]["delete"]
    assert runtime["responses"]["422"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorEnvelope"
    }
    assert "Retry-After" in runtime["responses"]["429"]["headers"]


def test_phase_three_contract_declares_ingestion_operations() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    paths = contract["paths"]

    expected_operations = {
        ("/v1/documents/{document_id}/retry", "post"): "retryDocument",
        ("/v1/documents/{document_id}/reindex", "post"): "reindexDocument",
        ("/v1/documents/{document_id}/chunks", "get"): "listDocumentChunks",
        ("/v1/documents/{document_id}/chunks/{chunk_id}", "get"): "getDocumentChunk",
    }

    for (path, method), operation_id in expected_operations.items():
        operation = paths[path][method]
        assert operation["operationId"] == operation_id
        if path.endswith("/retry"):
            assert operation["security"] == [{"sessionCookie": []}]
        else:
            assert operation["security"] == [
                {"sessionCookie": []},
                {"bearerApiKey": []},
            ]
        assert "500" in operation["responses"]

    retry_operation = paths["/v1/documents/{document_id}/retry"]["post"]
    assert {parameter["$ref"] for parameter in retry_operation["parameters"]} >= {
        "#/components/parameters/DocumentId",
        "#/components/parameters/CsrfToken",
    }
    reindex_operation = paths["/v1/documents/{document_id}/reindex"]["post"]
    assert {parameter["$ref"] for parameter in reindex_operation["parameters"]} >= {
        "#/components/parameters/DocumentId",
        "#/components/parameters/OptionalCsrfToken",
    }
    for path in (
        "/v1/documents/{document_id}/retry",
        "/v1/documents/{document_id}/reindex",
    ):
        operation = paths[path]["post"]
        assert "202" in operation["responses"]
        assert "409" in operation["responses"]
        assert "422" in operation["responses"]


def test_phase_three_contract_defines_bounded_processing_and_chunk_schemas() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    schemas = contract["components"]["schemas"]

    assert schemas["Document"]["properties"]["processing"]["$ref"].endswith(
        "/ProcessingMetadata"
    )
    assert schemas["ProcessingMetadata"]["properties"]["attempt_count"] == {
        "type": "integer",
        "minimum": 0,
        "maximum": 100,
    }
    assert schemas["FailureDetail"]["additionalProperties"] is False
    assert schemas["FailureDetail"]["properties"]["message"]["maxLength"] == 256
    assert (
        schemas["ProcessingProvenance"]["properties"]["embedding_dimension"]["const"]
        == 384
    )

    chunk = schemas["Chunk"]
    assert chunk["additionalProperties"] is False
    assert {
        "page_start",
        "page_end",
        "heading_path",
        "source_start",
        "source_end",
    } <= set(chunk["required"])
    assert chunk["properties"]["allowed_roles"]["minItems"] == 1
    assert chunk["properties"]["content_token_count"]["maximum"] == 8192
    assert chunk["properties"]["embedding"]["$ref"].endswith("/EmbeddingProvenance")
    assert schemas["ChunkList"]["properties"]["items"]["maxItems"] == 100

    public_schema_names = {
        "Chunk",
        "ChunkList",
        "DocumentProcessingResponse",
        "EmbeddingProvenance",
        "FailureDetail",
        "ProcessingMetadata",
        "ProcessingProvenance",
        "ReindexDocumentResponse",
        "RetryDocumentResponse",
    }
    forbidden_fields = {
        "storage_key",
        "storage_path",
        "session_secret",
        "csrf_token",
        "authorization_token",
        "embedding_vector",
    }
    for schema_name in public_schema_names:
        properties = schemas[schema_name].get("properties", {})
        assert forbidden_fields.isdisjoint(properties)


def test_phase_three_chunk_reads_are_acl_scoped_and_cursor_paginated() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text())
    list_chunks = contract["paths"]["/v1/documents/{document_id}/chunks"]["get"]

    assert "ACL" in list_chunks["description"]
    assert {parameter["$ref"] for parameter in list_chunks["parameters"]} >= {
        "#/components/parameters/DocumentId",
        "#/components/parameters/Limit",
        "#/components/parameters/Cursor",
    }
    assert list_chunks["responses"]["200"]["content"]["application/json"]["schema"][
        "$ref"
    ].endswith("/ChunkList")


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
        ("/v1/documents/{document_id}", "delete"),
        ("/v1/documents/{document_id}/retry", "post"),
        ("/v1/documents/{document_id}/reindex", "post"),
        ("/v1/documents/{document_id}/chunks", "get"),
        ("/v1/documents/{document_id}/chunks/{chunk_id}", "get"),
        ("/v1/search", "post"),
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
