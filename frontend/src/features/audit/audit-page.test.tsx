import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { useListAuditEvents } from "@/api/generated"
import { AuditPage } from "./audit-page"
import { AUDIT_ACTION_OPTIONS } from "./audit-filter-options"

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

  it("preserves filters while requesting the next cursor", async () => {
    const user = userEvent.setup()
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
    const actionInput = screen.getByRole("combobox", { name: "Filter action" })
    await user.click(actionInput)
    await user.type(actionInput, "search.completed")
    await user.click(await screen.findByRole("option", { name: "search.completed" }))
    await user.click(screen.getByRole("button", { name: "Next page" }))

    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({
          action: "search.completed",
          cursor: "cursor-2",
        }),
        expect.anything(),
      ),
    )
  })

  it("filters by a selected result and clears it with All", async () => {
    const user = userEvent.setup()
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    await user.click(screen.getByRole("combobox", { name: "Filter result" }))
    expect(
      await screen
        .findAllByRole("option")
        .then((options) => options.map((option) => option.textContent)),
    ).toEqual(["All", "ok", "denied", "failed", "error"])
    await user.click(await screen.findByRole("option", { name: "denied" }))

    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ result: "denied", cursor: undefined }),
        expect.anything(),
      ),
    )

    await user.click(screen.getByRole("combobox", { name: "Filter result" }))
    await user.click(await screen.findByRole("option", { name: "All" }))

    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ result: undefined }),
        expect.anything(),
      ),
    )
  })

  it("searches and selects a complete action from the catalog", async () => {
    const user = userEvent.setup()
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    const actionInput = screen.getByRole("combobox", { name: "Filter action" })
    await user.click(actionInput)
    await user.type(actionInput, "search.")

    await user.click(await screen.findByRole("option", { name: "search.completed" }))

    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ action: "search.completed" }),
        expect.anything(),
      ),
    )
  })

  it("switches from one selected action to another", async () => {
    const user = userEvent.setup()
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    const actionInput = screen.getByRole("combobox", { name: "Filter action" })
    await user.click(actionInput)
    await user.type(actionInput, "api_key.created")
    await user.click(await screen.findByRole("option", { name: "api_key.created" }))

    await user.click(actionInput)
    await user.clear(actionInput)
    await user.type(actionInput, "search.")
    await user.click(await screen.findByRole("option", { name: "search.completed" }))

    expect(actionInput).toHaveValue("search.completed")
    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ action: "search.completed" }),
        expect.anything(),
      ),
    )
  })

  it("does not submit an action fragment and exposes the complete catalog", async () => {
    const user = userEvent.setup()
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    const actionInput = screen.getByRole("combobox", { name: "Filter action" })
    await user.click(actionInput)
    await user.type(actionInput, "not-an-action")

    expect(await screen.findByText("No actions match.")).toBeInTheDocument()
    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ action: undefined }),
        expect.anything(),
      ),
    )

    await user.clear(actionInput)
    await user.keyboard("{ArrowDown}")

    const listbox = await screen.findByRole("listbox")
    expect(within(listbox).getAllByRole("option")).toHaveLength(AUDIT_ACTION_OPTIONS.length)
    expect(within(listbox).getByRole("option", { name: "document.deleted" })).toBeInTheDocument()
  })

  it("submits document.deleted as a complete action value", async () => {
    const user = userEvent.setup()
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)

    const actionInput = screen.getByRole("combobox", { name: "Filter action" })
    await user.click(actionInput)
    await user.type(actionInput, "document.deleted")
    await user.click(await screen.findByRole("option", { name: "document.deleted" }))

    await waitFor(() =>
      expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ action: "document.deleted" }),
        expect.anything(),
      ),
    )
  })

  it("keeps Actor ID exact-match behavior", () => {
    vi.mocked(useListAuditEvents).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null } },
    } as never)

    render(<AuditPage />)
    fireEvent.change(screen.getByLabelText("Filter actor"), {
      target: { value: "actor-123" },
    })

    expect(vi.mocked(useListAuditEvents)).toHaveBeenLastCalledWith(
      expect.objectContaining({ actor: "actor-123" }),
      expect.anything(),
    )
  })
})
