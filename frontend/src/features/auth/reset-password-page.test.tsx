import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useConfirmPasswordReset } from "@/api/generated"

import { ResetPasswordPage } from "./reset-password-page"

vi.mock("@/api/generated", () => ({
  useConfirmPasswordReset: vi.fn(),
}))

describe("ResetPasswordPage", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/reset-password#one-time-secret")
  })

  it("scrubs the fragment and submits the token in the generated mutation body", async () => {
    const mutate = vi.fn()
    vi.mocked(useConfirmPasswordReset).mockReturnValue({
      isPending: false,
      isError: false,
      mutate,
    } as unknown as ReturnType<typeof useConfirmPasswordReset>)
    render(
      <MemoryRouter initialEntries={["/reset-password#one-time-secret"]}>
        <ResetPasswordPage />
      </MemoryRouter>,
    )

    expect(window.location.hash).toBe("")
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "replacement password" },
    })
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "replacement password" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Set new password" }))

    await waitFor(() =>
      expect(mutate).toHaveBeenCalledWith(
        {
          data: {
            token: "one-time-secret",
            new_password: "replacement password",
          },
        },
        expect.any(Object),
      ),
    )
  })

  it("renders a missing-link state without a token", () => {
    window.history.replaceState({}, "", "/reset-password")
    vi.mocked(useConfirmPasswordReset).mockReturnValue({
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useConfirmPasswordReset>)
    render(
      <MemoryRouter initialEntries={["/reset-password"]}>
        <ResetPasswordPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Reset link unavailable")).toBeInTheDocument()
  })
})
