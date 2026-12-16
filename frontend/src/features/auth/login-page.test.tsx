import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useLogin } from "@/api/generated"

import { LoginPage } from "./login-page"

vi.mock("@/api/generated", () => ({ useLogin: vi.fn() }))

const loginMock = vi.mocked(useLogin)

describe("LoginPage", () => {
  beforeEach(() => vi.clearAllMocks())

  it("renders the idle form", () => {
    loginMock.mockReturnValue({ isPending: false, isError: false } as ReturnType<typeof useLogin>)
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Sign in", { selector: "div" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument()
  })

  it("shows a retryable error for a failed login", () => {
    loginMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { data: { error: { code: "rate_limited" } } } },
    } as ReturnType<typeof useLogin>)
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Too many attempts")).toBeInTheDocument()
  })

  it("disables submission while signing in", async () => {
    loginMock.mockReturnValue({ isPending: true, isError: false } as ReturnType<typeof useLogin>)
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    )
    const button = screen.getByRole("button", { name: "Signing in…" })
    expect(button).toBeDisabled()
    await userEvent.setup().click(button)
  })
})
