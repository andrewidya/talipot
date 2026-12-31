import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import { useChangePassword } from "@/api/generated"

import { AccountSecurityPage } from "./account-security-page"

vi.mock("@/api/generated", () => ({
  useChangePassword: vi.fn(),
}))

describe("AccountSecurityPage", () => {
  it("submits only the current and replacement password", async () => {
    const mutate = vi.fn()
    vi.mocked(useChangePassword).mockReturnValue({
      isPending: false,
      isError: false,
      mutate,
    } as unknown as ReturnType<typeof useChangePassword>)
    render(
      <MemoryRouter>
        <AccountSecurityPage />
      </MemoryRouter>,
    )

    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "old password" },
    })
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "new replacement password" },
    })
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "new replacement password" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Change password" }))

    await waitFor(() =>
      expect(mutate).toHaveBeenCalledWith(
        {
          data: {
            current_password: "old password",
            new_password: "new replacement password",
          },
        },
        expect.any(Object),
      ),
    )
  })

  it("shows a safe error when the session expires", () => {
    vi.mocked(useChangePassword).mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 401 } },
    } as unknown as ReturnType<typeof useChangePassword>)
    render(
      <MemoryRouter>
        <AccountSecurityPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Your session expired. Sign in again.")).toBeInTheDocument()
  })
})
