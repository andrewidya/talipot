import userEvent from "@testing-library/user-event"
import { render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { uploadDocument, type Collection } from "@/api/generated"

import { UploadDocumentDialog } from "./upload-document-dialog"

vi.mock("@/api/generated", () => ({ uploadDocument: vi.fn() }))

const uploadMock = vi.mocked(uploadDocument)
const collection: Collection = {
  id: "collection-1",
  name: "Product docs",
  chunk_size: 512,
  chunk_overlap: 64,
  created_at: "2026-12-17T00:00:00Z",
  updated_at: "2026-12-17T00:00:00Z",
}

describe("UploadDocumentDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    uploadMock.mockResolvedValue({
      data: { deduplicated: false },
      status: 202,
      headers: new Headers(),
    } as never)
  })

  it("submits a supported file", async () => {
    const user = userEvent.setup()
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={vi.fn()}
      />,
    )

    const file = new File(["hello"], "readme.txt", { type: "text/plain" })
    await user.upload(screen.getByLabelText("File"), file)
    await user.click(screen.getByRole("button", { name: "Upload document" }))

    await waitFor(() =>
      expect(uploadMock).toHaveBeenCalledWith(
        expect.objectContaining({ file, collection_id: collection.id }),
        expect.objectContaining({ signal: expect.any(AbortSignal) }),
      ),
    )
  })

  it("cancels a pending upload and aborts its transport", async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    let signal: AbortSignal | undefined
    uploadMock.mockImplementation((_data, options) => {
      signal = options?.signal ?? undefined
      return new Promise(() => {}) as never
    })
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={onOpenChange}
      />,
    )

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.txt", { type: "text/plain" }),
    )
    await user.click(screen.getByRole("button", { name: "Upload document" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "Uploading…" })).toBeDisabled())
    await user.click(screen.getByRole("button", { name: "Cancel" }))

    expect(signal?.aborted).toBe(true)
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })

  it("ignores a late response after cancellation", async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    let resolveUpload: ((value: never) => void) | undefined
    uploadMock.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpload = resolve
        }),
    )
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={onOpenChange}
      />,
    )

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.txt", { type: "text/plain" }),
    )
    await user.click(screen.getByRole("button", { name: "Upload document" }))
    await user.click(screen.getByRole("button", { name: "Cancel" }))
    resolveUpload?.({ data: { deduplicated: true }, status: 200, headers: new Headers() } as never)

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false))
    expect(
      screen.queryByText("This document already exists. No new ingestion job was created."),
    ).not.toBeInTheDocument()
  })

  it("uses browser MIME as a validation hint without rejecting generic MIME", async () => {
    const user = userEvent.setup()
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={vi.fn()}
      />,
    )

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.pdf", { type: "text/plain" }),
    )
    expect(
      screen.getByText("The browser-reported file type does not match the file extension."),
    ).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Upload document" })).toBeDisabled()

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.txt", { type: "application/octet-stream" }),
    )
    expect(
      screen.queryByText("The browser-reported file type does not match the file extension."),
    ).not.toBeInTheDocument()
  })

  it("shows a safe failure message", async () => {
    const user = userEvent.setup()
    uploadMock.mockRejectedValue({ response: { status: 500 } })
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={vi.fn()}
      />,
    )

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.txt", { type: "text/plain" }),
    )
    await user.click(screen.getByRole("button", { name: "Upload document" }))

    await waitFor(() =>
      expect(
        screen.getByText("Check the file and collection, then try again."),
      ).toBeInTheDocument(),
    )
  })

  it("explains a deduplicated upload after the server confirms it", async () => {
    const user = userEvent.setup()
    const onOpenChange = vi.fn()
    uploadMock.mockResolvedValue({
      data: { deduplicated: true },
      status: 200,
      headers: new Headers(),
    } as never)
    render(
      <UploadDocumentDialog
        collections={[collection]}
        aclLabels={["public"]}
        open
        onOpenChange={onOpenChange}
      />,
    )

    await user.upload(
      screen.getByLabelText("File"),
      new File(["hello"], "readme.txt", { type: "text/plain" }),
    )
    await user.click(screen.getByRole("button", { name: "Upload document" }))

    await waitFor(() =>
      expect(
        screen.getByText("This document already exists. No new ingestion job was created."),
      ).toBeInTheDocument(),
    )
    expect(onOpenChange).not.toHaveBeenCalledWith(false)
  })
})
