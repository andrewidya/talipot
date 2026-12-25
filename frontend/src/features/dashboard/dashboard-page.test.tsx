import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import { useGetObservabilitySummary, useGetSession } from "@/api/generated"
import { DashboardPage } from "./dashboard-page"
import { DesignPage } from "@/features/design/design-page"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { role: "owner" } },
  })),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: {
      data: {
        generated_at: "2026-01-01T00:00:00Z",
        role: "owner",
        window: "24h",
        snapshot: {
          available: true,
          collections_count: 0,
          documents_count: 0,
          members_count: 1,
          chunks_count: 0,
          documents_by_status: { queued: 0, processing: 0, ready: 0, failed: 0 },
        },
        ingestion: {
          available: true,
          queued_count: 0,
          processing_count: 0,
          ready_count: 0,
          failed_count: 0,
        },
        activity: {
          available: true,
          search_count: 0,
          search_failure_count: 0,
          average_latency_ms: 0,
        },
        workers: { available: true, workers: [] },
      },
    },
  })),
}))

describe("dashboard and design pages", () => {
  it("renders the operational dashboard", () => {
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Workspace health at a glance.")).toBeInTheDocument()
    expect(screen.getByText("Ingestion status")).toBeInTheDocument()
  })

  it("renders the development design preview", () => {
    render(<DesignPage />)
    expect(screen.getByText("Interface inventory")).toBeInTheDocument()
    expect(screen.getByText("Primitive states")).toBeInTheDocument()
    expect(screen.getByText("--rb-teal-600")).toBeInTheDocument()
  })

  it("hides manager-only metrics for viewers and shows partial state", () => {
    vi.mocked(useGetSession).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { role: "viewer" } },
    } as never)
    vi.mocked(useGetObservabilitySummary).mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          generated_at: "2026-01-01T00:00:00Z",
          role: "viewer",
          window: "24h",
          snapshot: {
            available: true,
            collections_count: 1,
            documents_count: 2,
            documents_by_status: { queued: 0, processing: 0, ready: 2, failed: 0 },
          },
          ingestion: {
            available: false,
            error_code: "ingestion_unavailable",
          },
          activity: { available: false, error_code: "role_restricted" },
          workers: { available: false, error_code: "role_restricted" },
        },
      },
    } as never)

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    )

    expect(screen.getByText("Ingestion metrics partially unavailable")).toBeInTheDocument()
    expect(screen.queryByText("Members")).not.toBeInTheDocument()
    expect(
      screen.getByText("Activity metrics are restricted to workspace managers."),
    ).toBeInTheDocument()
  })
})
