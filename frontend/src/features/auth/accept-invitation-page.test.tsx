import { act, render, screen } from "@testing-library/react"
import { MemoryRouter, Route, Routes } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useAcceptInvitation, usePreviewInvitation } from "@/api/generated"

import { AcceptInvitationPage } from "./accept-invitation-page"

vi.mock("@/api/generated", () => ({
  useAcceptInvitation: vi.fn(),
  usePreviewInvitation: vi.fn(),
}))

const acceptMock = vi.mocked(useAcceptInvitation)
const previewMock = vi.mocked(usePreviewInvitation)

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/invitations/test-token"]}>
      <Routes>
        <Route path="/invitations/:token" element={<AcceptInvitationPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("AcceptInvitationPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    acceptMock.mockReturnValue({ isPending: false, isError: false } as ReturnType<
      typeof useAcceptInvitation
    >)
  })

  it("renders the invitation form for a valid token", () => {
    previewMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          workspace: { name: "Acme" },
          email: "new@example.com",
          role: "editor",
          acl_roles: ["public"],
          expires_at: "2026-12-20T00:00:00Z",
        },
        status: 200,
      },
    } as ReturnType<typeof usePreviewInvitation>)
    renderPage()
    expect(screen.getByText("Join Acme")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Accept invitation" })).toBeInTheDocument()
  })

  it("renders a generic error for an invalid invitation", () => {
    previewMock.mockReturnValue({ isPending: false, isError: true } as ReturnType<
      typeof usePreviewInvitation
    >)
    renderPage()
    expect(screen.getByText("Invitation unavailable")).toBeInTheDocument()
  })

  it("renders loading while preview is pending", () => {
    previewMock.mockReturnValue({ isPending: true, isError: false } as ReturnType<
      typeof usePreviewInvitation
    >)
    renderPage()
    expect(screen.getByText("Loading invitation…")).toBeInTheDocument()
  })

  it("replaces the invitation URL after acceptance", async () => {
    previewMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          workspace: { name: "Acme" },
          email: "new@example.com",
          role: "editor",
          acl_roles: ["public"],
          expires_at: "2026-12-20T00:00:00Z",
        },
        status: 200,
      },
    } as ReturnType<typeof usePreviewInvitation>)
    const replaceState = vi.spyOn(window.history, "replaceState")
    let onSuccess: (() => Promise<void>) | undefined
    acceptMock.mockImplementation(((options: {
      mutation?: { onSuccess?: () => Promise<void> }
    }) => {
      onSuccess = options.mutation?.onSuccess
      return { isPending: false, isError: false }
    }) as typeof useAcceptInvitation)

    renderPage()
    await act(async () => onSuccess?.())

    expect(replaceState).toHaveBeenCalledWith({}, "", "/")
    replaceState.mockRestore()
  })
})
