import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { useGetSession, useGetWorkspaceSettings, useUpdateWorkspaceSettings } from "@/api/generated"
import { SettingsPage } from "./settings-page"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(),
  useGetWorkspaceSettings: vi.fn(),
  useUpdateWorkspaceSettings: vi.fn(),
}))

describe("SettingsPage", () => {
  it("keeps deployment values read-only and submits metadata", () => {
    vi.mocked(useGetWorkspaceSettings).mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          id: "tenant-1",
          name: "Talipot",
          slug: "talipot",
          deployment: {
            embedding_model: "model",
            embedding_revision: "rev",
            embedding_dimension: 384,
            worker_concurrency: 2,
            upload_max_bytes: 100,
            parser_max_bytes: 100,
            ingestion_max_attempts: 3,
            retrieval_rate_limit_attempts: 30,
            retrieval_rate_limit_window_seconds: 60,
          },
        },
      },
    } as never)
    const mutate = vi.fn()
    vi.mocked(useUpdateWorkspaceSettings).mockReturnValue({
      isPending: false,
      isError: false,
      isSuccess: false,
      mutate,
    } as never)
    vi.mocked(useGetSession).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { role: "owner" } },
    } as never)

    render(<SettingsPage />)

    expect(screen.getByDisplayValue("talipot")).toHaveAttribute("readonly")
    fireEvent.change(screen.getByLabelText("Workspace name"), { target: { value: "New name" } })
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }))
    expect(mutate).toHaveBeenCalledWith(
      expect.objectContaining({ data: { name: "New name" } }),
      expect.anything(),
    )
  })

  it("keeps metadata read-only for viewers", () => {
    vi.mocked(useGetWorkspaceSettings).mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          id: "tenant-1",
          name: "Talipot",
          slug: "talipot",
          deployment: {},
        },
      },
    } as never)
    vi.mocked(useGetSession).mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { role: "viewer" } },
    } as never)
    vi.mocked(useUpdateWorkspaceSettings).mockReturnValue({
      isPending: false,
      isError: false,
      isSuccess: false,
      mutate: vi.fn(),
    } as never)

    render(<SettingsPage />)

    expect(
      screen.getByText("Only workspace owners and admins can edit workspace metadata."),
    ).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument()
  })
})
