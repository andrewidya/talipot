from pathlib import Path

import yaml

CONTRACT = yaml.safe_load(
    (Path(__file__).parents[2] / "contracts" / "openapi.yaml").read_text()
)


def test_api_key_schemas_are_bounded_and_redacted() -> None:
    schemas = CONTRACT["components"]["schemas"]
    assert schemas["ApiKey"]["additionalProperties"] is False
    assert schemas["CreatedApiKey"]["allOf"][1]["required"] == ["secret"]
    assert "secret_hash" not in schemas["ApiKey"]["properties"]
    assert schemas["CreateApiKeyRequest"]["additionalProperties"] is False
    assert schemas["CreateApiKeyRequest"]["properties"]["name"]["maxLength"] == 120
    assert schemas["CreateApiKeyRequest"]["properties"]["acl_roles"]["maxItems"] == 64


def test_api_key_routes_are_session_only_and_no_store() -> None:
    paths = CONTRACT["paths"]
    for path, method in (
        ("/v1/api-keys", "post"),
        ("/v1/api-keys", "get"),
        ("/v1/api-keys/{key_id}", "delete"),
        ("/v1/mcp/info", "get"),
    ):
        operation = paths[path][method]
        assert operation["security"] == [{"sessionCookie": []}]
    assert (
        "Cache-Control" in paths["/v1/api-keys"]["post"]["responses"]["201"]["headers"]
    )
    assert (
        "Cache-Control" in paths["/v1/api-keys"]["get"]["responses"]["200"]["headers"]
    )
    assert (
        "Cache-Control" in paths["/v1/mcp/info"]["get"]["responses"]["200"]["headers"]
    )


def test_bearer_route_matrix_and_csrf_contract() -> None:
    paths = CONTRACT["paths"]
    for path, method in (
        ("/v1/collections", "get"),
        ("/v1/collections/{collection_id}", "get"),
        ("/v1/documents", "get"),
        ("/v1/documents", "post"),
        ("/v1/documents/{document_id}", "get"),
        ("/v1/documents/{document_id}/reindex", "post"),
        ("/v1/documents/{document_id}/chunks", "get"),
        ("/v1/documents/{document_id}/chunks/{chunk_id}", "get"),
        ("/v1/search", "post"),
    ):
        assert paths[path][method]["security"] == [
            {"sessionCookie": []},
            {"bearerApiKey": []},
        ]
    upload_parameters = paths["/v1/documents"]["post"]["parameters"]
    reindex_parameters = paths["/v1/documents/{document_id}/reindex"]["post"][
        "parameters"
    ]
    assert any(
        "OptionalCsrfToken" in parameter["$ref"] for parameter in upload_parameters
    )
    assert any(
        "OptionalCsrfToken" in parameter["$ref"] for parameter in reindex_parameters
    )


def test_management_contract_rejects_unknown_fields_and_supports_idempotency() -> None:
    schemas = CONTRACT["components"]["schemas"]
    assert schemas["CreateApiKeyRequest"]["additionalProperties"] is False
    parameters = CONTRACT["paths"]["/v1/api-keys"]["post"]["parameters"]
    assert any("IdempotencyKey" in parameter["$ref"] for parameter in parameters)
    for response_code in ("401", "403", "409", "422"):
        assert (
            "#/components/responses/"
            in CONTRACT["paths"]["/v1/api-keys"]["post"]["responses"][response_code][
                "$ref"
            ]
        )
