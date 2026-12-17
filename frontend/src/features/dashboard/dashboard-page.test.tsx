import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"

import { DashboardPage } from "./dashboard-page"
import { DesignPage } from "@/features/design/design-page"

describe("dashboard and design pages", () => {
  it("renders the dashboard empty shell", () => {
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    )
    expect(screen.getByText("Your workspace is ready.")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /manage members/i })).toHaveAttribute(
      "href",
      "/members",
    )
  })

  it("renders the development design preview", () => {
    render(<DesignPage />)
    expect(screen.getByText("Interface inventory")).toBeInTheDocument()
    expect(screen.getByText("Primitive states")).toBeInTheDocument()
    expect(screen.getByText("--rb-teal-600")).toBeInTheDocument()
  })
})
