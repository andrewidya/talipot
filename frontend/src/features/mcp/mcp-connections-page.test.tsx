import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useGetMcpInfo, useGetSession } from "@/api/generated"

import { McpConnectionsPage } from "./mcp-connections-page"

vi.mock("@/api/generated", () => ({
  useGetMcpInfo: vi.fn(),
  useGetSession: vi.fn(),
}))

describe("McpConnectionsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useGetSession).mockReturnValue({
      isPending: false,
      data: { data: { role: "owner" } },
    } as never)
  })

  it("renders safe connection guidance without an API secret", () => {
    vi.mocked(useGetMcpInfo).mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          endpoint: "http://localhost:8000/mcp",
          stdio_command: "python -m app.mcp.stdio",
          url_env: "RAG_BRAIN_URL",
          api_key_env: "RAG_BRAIN_API_KEY",
        },
      },
    } as never)

    render(<McpConnectionsPage />)

    expect(screen.getByText("MCP Connections")).toBeInTheDocument()
    expect(screen.getByText(/paste-your-api-key/)).toBeInTheDocument()
    expect(screen.queryByText(/rbk_[A-Za-z0-9]/)).not.toBeInTheDocument()
  })

  it("renders forbidden state", () => {
    vi.mocked(useGetMcpInfo).mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
    } as never)

    render(<McpConnectionsPage />)

    expect(screen.getByText("MCP access restricted")).toBeInTheDocument()
  })
})
