import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { ApiKeyScope, useCreateApiKey } from "@/api/generated"

import { ApiKeyCreateDialog } from "./api-key-create-dialog"

vi.mock("@/api/generated", () => ({
  ApiKeyScope: { read: "read", ingest: "ingest" },
  useCreateApiKey: vi.fn(),
}))

describe("ApiKeyCreateDialog", () => {
  it("keeps the one-time secret out of browser storage", () => {
    vi.mocked(useCreateApiKey).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { secret: "tlpt_prefix_secret" } },
      reset: vi.fn(),
    } as never)

    render(<ApiKeyCreateDialog labels={["public"]} onCreated={vi.fn()} />)
    fireEvent.click(screen.getByRole("button", { name: "Create API key" }))

    expect(screen.getByDisplayValue("tlpt_prefix_secret")).toBeInTheDocument()
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
    expect(ApiKeyScope.read).toBe("read")
  })
})
