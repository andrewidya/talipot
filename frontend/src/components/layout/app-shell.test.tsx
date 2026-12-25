import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useGetSession, useLogout } from "@/api/generated"

import { AppShell } from "./app-shell"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(),
  useLogout: vi.fn(),
}))

const getSessionMock = vi.mocked(useGetSession)
const logoutMock = vi.mocked(useLogout)
const logoutMutateMock = vi.fn()

describe("AppShell", () => {
  beforeEach(() => {
    localStorage.clear()
    getSessionMock.mockReturnValue({
      data: {
        data: {
          workspace: { name: "Acme" },
          user: { display_name: "Ana", email: "ana@example.com" },
        },
      },
    } as ReturnType<typeof useGetSession>)
    logoutMutateMock.mockReset()
    logoutMock.mockReturnValue({
      mutate: logoutMutateMock,
      isPending: false,
    } as unknown as ReturnType<typeof useLogout>)
  })

  it("renders navigation and persists collapsed state", async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppShell>content</AppShell>
      </MemoryRouter>,
    )

    expect(screen.getByText("Talipot RAG")).toBeInTheDocument()
    expect(screen.getByText("Dashboard")).toBeInTheDocument()
    expect(screen.getByText("Members")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }))
    expect(localStorage.getItem("rag-sidebar-collapsed")).toBe("true")
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument()
  })

  it("opens the account menu and starts logout", async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppShell>content</AppShell>
      </MemoryRouter>,
    )

    const accountButton = screen.getByRole("button", { name: "Account menu" })
    await user.click(accountButton)

    await waitFor(() => expect(accountButton).toHaveAttribute("aria-expanded", "true"))
    expect(screen.getByText("ana@example.com")).toBeInTheDocument()
    await user.click(screen.getByRole("menuitem", { name: /sign out/i }))

    expect(logoutMutateMock).toHaveBeenCalledWith(undefined, {
      onSuccess: expect.any(Function),
    })
  })
})
