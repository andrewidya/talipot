import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { useListAuditEvents } from "@/api/generated"
import { AuditPage } from "./audit-page"

vi.mock("@/api/generated", () => ({ useListAuditEvents: vi.fn() }))

describe("AuditPage", () => {
  it("renders a filtered-empty state", () => {
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    expect(screen.getByText("No audit events have been recorded yet.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /refresh/i })).toBeInTheDocument()
  })

  it("preserves filters while requesting the next cursor", () => {
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          items: [
            {
              id: "event-1",
              created_at: "2026-01-01T00:00:00Z",
              actor_type: "user",
              actor_id: "user-1",
              action: "search.completed",
              result: "ok",
              request_id: "req-1",
              metadata: { result_count: 1 },
            },
          ],
          next_cursor: "cursor-2",
        },
      },
    } as never)

    render(<AuditPage />)
    fireEvent.change(screen.getByLabelText("Filter action"), {
      target: { value: "search.completed" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Next page" }))

    expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
      expect.objectContaining({
        action: "search.completed",
        cursor: "cursor-2",
      }),
      expect.anything(),
    )
  })
})
