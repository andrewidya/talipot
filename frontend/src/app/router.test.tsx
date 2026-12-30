import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import { AppRouter } from "./router"

vi.mock("@/features/auth/session-gate", () => ({
  SessionGate: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

vi.mock("@/components/layout/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

vi.mock("@/api/generated", () => ({
  ApiKeyScope: { read: "read", ingest: "ingest" },
  useCreateApiKey: () => ({ isPending: false, isError: false }),
  useGetMcpInfo: () => ({ isPending: false, isError: false, data: { data: {} } }),
  useGetSession: () => ({ isPending: false, isError: false, data: { data: { role: "owner" } } }),
  useGetObservabilitySummary: () => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  }),
  useListAuditEvents: () => ({
    isPending: false,
    isError: false,
    data: { data: { items: [], next_cursor: null } },
  }),
  useGetWorkspaceSettings: () => ({
    isPending: false,
    isError: false,
    data: { data: { id: "tenant-1", name: "Talipot", slug: "talipot", deployment: {} } },
  }),
  useUpdateWorkspaceSettings: () => ({
    isPending: false,
    isError: false,
    isSuccess: false,
    mutate: vi.fn(),
  }),
  useListAclLabels: () => ({ isPending: false, isError: false, data: { data: { items: [] } } }),
  useListApiKeys: () => ({ isPending: false, isError: false, data: { data: { items: [] } } }),
  useRevokeApiKey: () => ({ isPending: false, isError: false }),
  useListCollections: () => ({ data: { data: { items: [] } }, isError: false, isPending: false }),
  useSearchContent: () => ({
    isPending: false,
    isError: false,
    isSuccess: false,
    data: undefined,
    error: null,
    mutate: vi.fn(),
  }),
}))

describe("AppRouter", () => {
  it("renders the retrieval playground route", () => {
    render(
      <MemoryRouter initialEntries={["/playground"]}>
        <AppRouter />
      </MemoryRouter>,
    )

    expect(screen.getByRole("heading", { name: /find the thread/i })).toBeInTheDocument()
  })

  it("renders the audit and settings routes", () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={["/audit"]}>
        <AppRouter />
      </MemoryRouter>,
    )
    expect(screen.getByRole("heading", { name: /audit log/i })).toBeInTheDocument()
    unmount()

    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <AppRouter />
      </MemoryRouter>,
    )
    expect(screen.getByRole("heading", { name: "Settings" })).toBeInTheDocument()
  })
})
