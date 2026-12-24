import asyncio
import os

import httpx2
from mcp import types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server


def _remote_url() -> str:
    base_url = os.environ.get("RAG_BRAIN_URL")
    api_key = os.environ.get("RAG_BRAIN_API_KEY")
    if not base_url or not api_key:
        raise RuntimeError("RAG_BRAIN_URL and RAG_BRAIN_API_KEY are required")
    normalized = base_url.rstrip("/")
    return normalized if normalized.endswith("/mcp") else f"{normalized}/mcp"


async def run_proxy() -> None:
    api_key = os.environ["RAG_BRAIN_API_KEY"]
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx2.Timeout(30, read=300),
        ) as http_client,
        streamable_http_client(_remote_url(), http_client=http_client) as (
            remote_read,
            remote_write,
        ),
        ClientSession(remote_read, remote_write) as remote,
    ):
        await remote.initialize()

        async def list_tools(_ctx, params):
            return await remote.list_tools(cursor=params.cursor if params else None)

        async def call_tool(_ctx, params: types.CallToolRequestParams):
            return await remote.call_tool(params.name, arguments=params.arguments or {})

        server = Server(
            "RAG Brain MCP stdio proxy",
            on_list_tools=list_tools,
            on_call_tool=call_tool,
        )
        async with stdio_server() as (local_read, local_write):
            await server.run(
                local_read,
                local_write,
                server.create_initialization_options(),
            )


def main() -> None:
    asyncio.run(run_proxy())


if __name__ == "__main__":
    main()
