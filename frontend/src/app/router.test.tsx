import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import { AppRouter } from "./router"

vi.mock("@/features/auth/session-gate", () => ({
  SessionGate: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

vi.mock("@/components/layout/app-shell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}))

vi.mock("@/api/generated", () => ({
  useListCollections: () => ({ data: { data: { items: [] } }, isError: false, isPending: false }),
  useSearchContent: () => ({
    isPending: false,
    isError: false,
    isSuccess: false,
    data: undefined,
    error: null,
    mutate: vi.fn(),
  }),
}))

describe("AppRouter", () => {
  it("renders the retrieval playground route", () => {
    render(
      <MemoryRouter initialEntries={["/playground"]}>
        <AppRouter />
      </MemoryRouter>,
    )

    expect(screen.getByRole("heading", { name: /find the thread/i })).toBeInTheDocument()
  })
})
