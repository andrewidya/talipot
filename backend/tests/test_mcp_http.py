from fastapi.testclient import TestClient

from app.main import app
from app.mcp.server import mcp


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
