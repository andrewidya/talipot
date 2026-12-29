import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from talipot.core.rbac import Principal
from talipot.main import app
from talipot.mcp import server as mcp_server
from talipot.mcp.server import mcp
from talipot.models.acl_label import AclLabel
from talipot.models.tenant import Tenant
from talipot.services.api_keys import create_key


def test_mcp_requires_bearer_auth_and_no_store() -> None:
    with TestClient(app, follow_redirects=False) as client:
        response = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
    assert response.status_code == 401
    assert response.headers.get("location") is None
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["error"]["code"] == "unauthenticated"


def test_mcp_registers_exactly_four_strict_tools() -> None:
    tools = mcp._tool_manager.list_tools()
    assert {tool.name for tool in tools} == {
        "search_knowledge",
        "get_document",
        "list_collections",
        "ingest_text",
    }
    assert all(tool.parameters["additionalProperties"] is False for tool in tools)


def _mcp_http_message(response):
    assert response.status_code == 200
    if response.headers["content-type"].startswith("application/json"):
        return response.json()
    return next(
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: {")
    )


def _initialize_mcp_http(client: TestClient) -> None:
    initialized = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "validation-test", "version": "1.0"},
            },
        },
    )
    result = _mcp_http_message(initialized)["result"]
    client.headers["MCP-Protocol-Version"] = result["protocolVersion"]
    if session_id := initialized.headers.get("MCP-Session-Id"):
        client.headers["MCP-Session-Id"] = session_id
    notification = client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}
    )
    assert notification.status_code == 202


def test_mcp_http_rejects_missing_required_tool_fields(db_session, monkeypatch) -> None:
    tenant = Tenant(name="MCP validation", slug="mcp-validation")
    db_session.add(tenant)
    db_session.flush()
    db_session.add(AclLabel(tenant_id=tenant.id, name="public"))
    db_session.flush()
    _, token = create_key(
        db_session,
        principal=Principal(None, tenant.id, "owner", ("public",)),
        name="MCP validation",
        scopes=["read", "ingest"],
        acl_roles=["public"],
        expires_at=None,
    )
    db_session.commit()
    monkeypatch.setattr(
        mcp_server, "SessionLocal", sessionmaker(bind=db_session.get_bind())
    )
    tool_operation = Mock()
    monkeypatch.setattr(mcp_server, "_run_tool", tool_operation)
    with TestClient(
        app,
        base_url="http://localhost:8000",
        headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        },
    ) as client:
        _initialize_mcp_http(client)
        for request_id, (tool, arguments) in enumerate(
            [
                ("search_knowledge", {}),
                ("get_document", {}),
                ("ingest_text", {"collection_id": str(uuid4())}),
            ],
            start=2,
        ):
            response = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": arguments},
                },
            )
            message = _mcp_http_message(response)
            assert message["id"] == request_id
            assert message["result"]["isError"] is True
            error = json.loads(message["result"]["content"][0]["text"])["error"]
            assert error["code"] == "validation_error"

    tool_operation.assert_not_called()


def test_mcp_lifespan_configures_model_runtime_on_active_app() -> None:
    with TestClient(app):
        mcp_route = next(
            route for route in app.routes if getattr(route, "path", None) == ""
        )

        assert mcp_route.app._embedding_runtime is app.state.embedding_runtime
        assert mcp_route.app._reranker_runtime is app.state.reranker_runtime


def test_mcp_middleware_exposes_runtime_in_request_state(monkeypatch) -> None:
    captured_state = {}

    class FakeDatabase:
        def commit(self) -> None:
            pass

        def rollback(self) -> None:
            pass

        def close(self) -> None:
            pass

    async def downstream(scope, _receive, _send):
        captured_state.update(scope["state"])

    database = FakeDatabase()
    monkeypatch.setattr(mcp_server, "SessionLocal", lambda: database)
    monkeypatch.setattr(
        mcp_server,
        "get_authenticated_api_key",
        lambda *_args, **_kwargs: SimpleNamespace(principal=object()),
    )
    embedding_runtime = object()
    reranker_runtime = object()
    middleware = mcp_server.McpAuthMiddleware(downstream)
    middleware.configure_runtime(
        embedding_runtime=embedding_runtime,
        reranker_runtime=reranker_runtime,
    )

    asyncio.run(
        middleware(
            {
                "type": "http",
                "headers": [(b"authorization", b"Bearer test")],
                "state": {"request_id": "req_test"},
            },
            None,
            None,
        )
    )

    assert captured_state["embedding_runtime"] is embedding_runtime
    assert captured_state["reranker_runtime"] is reranker_runtime
