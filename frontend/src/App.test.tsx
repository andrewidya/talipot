import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useLogin } from "@/api/generated"
import App from "./App"

vi.mock("@/api/generated", () => ({
  ApiKeyScope: { read: "read", ingest: "ingest" },
  useLogin: vi.fn(),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  })),
}))

describe("App", () => {
  beforeEach(() => {
    vi.mocked(useLogin).mockReturnValue({
      isPending: false,
      isError: false,
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useLogin>)
  })

  it("renders the login route inside its router context", () => {
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>,
    )
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument()
  })
})
