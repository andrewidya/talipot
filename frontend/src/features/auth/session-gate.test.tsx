import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { MemoryRouter, Route, Routes } from "react-router"

import { useGetCsrfToken, useGetSession } from "@/api/generated"

import { SessionGate } from "./session-gate"

vi.mock("@/api/generated", () => ({
  useGetCsrfToken: vi.fn(),
  useGetSession: vi.fn(),
}))

const getCsrfTokenMock = vi.mocked(useGetCsrfToken)
const getSessionMock = vi.mocked(useGetSession)

function renderGate() {
  return render(
    <MemoryRouter initialEntries={["/members"]}>
      <Routes>
        <Route path="/members" element={<SessionGate>member content</SessionGate>} />
        <Route path="/login" element={<div>login page</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("SessionGate", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getCsrfTokenMock.mockReturnValue({ isPending: true } as ReturnType<typeof useGetCsrfToken>)
  })

  it("renders loading skeleton while the session is pending", () => {
    getSessionMock.mockReturnValue({ isPending: true } as ReturnType<typeof useGetSession>)

    renderGate()

    expect(screen.queryByText("member content")).not.toBeInTheDocument()
  })

  it("redirects unauthenticated users to login", () => {
    getSessionMock.mockReturnValue({
      isPending: false,
      isSuccess: false,
      isError: true,
      error: { response: { status: 401 } },
    } as ReturnType<typeof useGetSession>)

    renderGate()

    expect(screen.getByText("login page")).toBeInTheDocument()
  })

  it("renders a session error state for non-auth failures", () => {
    getSessionMock.mockReturnValue({
      isPending: false,
      isSuccess: false,
      isError: true,
      error: { response: { status: 503 } },
    } as ReturnType<typeof useGetSession>)

    renderGate()

    expect(screen.getByText("Workspace unavailable")).toBeInTheDocument()
  })

  it("renders children only after the session-bound token is loaded", () => {
    getSessionMock.mockReturnValue({
      isPending: false,
      isSuccess: true,
      isError: false,
    } as ReturnType<typeof useGetSession>)
    getCsrfTokenMock.mockReturnValue({
      isPending: false,
      isFetching: false,
      isSuccess: true,
      data: { data: { csrf_token: "stable-token" } },
    } as ReturnType<typeof useGetCsrfToken>)

    renderGate()

    expect(screen.getByText("member content")).toBeInTheDocument()
  })

  it("keeps the session available when the same token is fetched again", () => {
    getSessionMock.mockReturnValue({
      isPending: false,
      isSuccess: true,
      isError: false,
    } as ReturnType<typeof useGetSession>)
    getCsrfTokenMock.mockReturnValue({
      isPending: false,
      isFetching: false,
      isSuccess: true,
      data: { data: { csrf_token: "stable-token" } },
    } as ReturnType<typeof useGetCsrfToken>)

    const view = renderGate()
    view.rerender(
      <MemoryRouter initialEntries={["/members"]}>
        <Routes>
          <Route path="/members" element={<SessionGate>member content</SessionGate>} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByText("member content")).toBeInTheDocument()
  })

  it("renders a security error when CSRF issuance fails", () => {
    getSessionMock.mockReturnValue({
      isPending: false,
      isSuccess: true,
      isError: false,
    } as ReturnType<typeof useGetSession>)
    getCsrfTokenMock.mockReturnValue({
      isPending: false,
      isFetching: false,
      isError: true,
    } as ReturnType<typeof useGetCsrfToken>)

    renderGate()

    expect(screen.getByText("Security token unavailable")).toBeInTheDocument()
  })
})
