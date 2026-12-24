import { render, screen } from "@testing-library/react"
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

describe("AppShell", () => {
  beforeEach(() => {
    localStorage.clear()
    getSessionMock.mockReturnValue({
      data: {
        data: {
          workspace: { name: "Acme" },
          user: { display_name: "Ana" },
        },
      },
    } as ReturnType<typeof useGetSession>)
    logoutMock.mockReturnValue({ mutate: vi.fn(), isPending: false } as unknown as ReturnType<
      typeof useLogout
    >)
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
})
