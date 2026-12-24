import asyncio
from types import SimpleNamespace

from fastapi.testclient import TestClient

from talipot.main import app
from talipot.mcp import server as mcp_server
from talipot.mcp.server import mcp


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
