import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useCreateApiKey,
  useGetSession,
  useListAclLabels,
  useListApiKeys,
  useRevokeApiKey,
} from "@/api/generated"

import { ApiKeysPage } from "./api-keys-page"

vi.mock("@/api/generated", () => ({
  ApiKeyScope: { read: "read", ingest: "ingest" },
  useCreateApiKey: vi.fn(),
  useGetSession: vi.fn(),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  })),
  useListAclLabels: vi.fn(),
  useListApiKeys: vi.fn(),
  useRevokeApiKey: vi.fn(),
}))

const sessionMock = vi.mocked(useGetSession)
const labelsMock = vi.mocked(useListAclLabels)
const keysMock = vi.mocked(useListApiKeys)

describe("ApiKeysPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionMock.mockReturnValue({ isPending: false, data: { data: { role: "owner" } } } as never)
    labelsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [{ name: "public" }] } },
    } as never)
    vi.mocked(useCreateApiKey).mockReturnValue({ isPending: false, isError: false } as never)
    vi.mocked(useRevokeApiKey).mockReturnValue({ isPending: false, isError: false } as never)
  })

  it("renders the empty state without a secret", () => {
    keysMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<ApiKeysPage />)

    expect(screen.getByText("No API keys yet")).toBeInTheDocument()
    expect(screen.queryByText(/tlpt_/)).not.toBeInTheDocument()
  })

  it("renders the forbidden state", () => {
    keysMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
    } as never)

    render(<ApiKeysPage />)

    expect(screen.getByText("API key access restricted")).toBeInTheDocument()
  })
})
