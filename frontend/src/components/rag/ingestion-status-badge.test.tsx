import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { IngestionStatusBadge } from "./ingestion-status-badge"

describe("IngestionStatusBadge", () => {
  it("renders failed status with a text label and icon", () => {
    render(<IngestionStatusBadge status="failed" />)

    expect(screen.getByText("Failed")).toBeInTheDocument()
    expect(screen.getByText("Failed").previousElementSibling).toHaveAttribute("aria-hidden", "true")
  })
})
