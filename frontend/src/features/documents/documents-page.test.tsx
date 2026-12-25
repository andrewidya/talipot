import { fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useGetSession,
  useListAclLabels,
  useListCollections,
  useListDocuments,
  useReindexDocument,
  useRetryDocument,
} from "@/api/generated"

import { DocumentsPage } from "./documents-page"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  })),
  useListAclLabels: vi.fn(),
  useListCollections: vi.fn(),
  useListDocuments: vi.fn(),
  getGetDocumentQueryKey: vi.fn((documentId: string) => [`/v1/documents/${documentId}`]),
  useUploadDocument: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  useGetDocument: vi.fn(() => ({ isPending: false, isError: false })),
  useRetryDocument: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  useReindexDocument: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
}))

const sessionMock = vi.mocked(useGetSession)
const labelsMock = vi.mocked(useListAclLabels)
const collectionsMock = vi.mocked(useListCollections)
const documentsMock = vi.mocked(useListDocuments)
const retryMock = vi.mocked(useRetryDocument)
const reindexMock = vi.mocked(useReindexDocument)

const document = {
  id: "document-1",
  collection_id: "collection-1",
  title: "Handbook",
  original_filename: "handbook.md",
  mime_type: "text/markdown",
  size_bytes: 100,
  content_hash: "a".repeat(64),
  status: "ready" as const,
  allowed_roles: ["public"],
  metadata: {},
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
}

describe("DocumentsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionMock.mockReturnValue({
      isPending: false,
      data: { data: { role: "owner" } },
    } as ReturnType<typeof useGetSession>)
    collectionsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListCollections>)
    labelsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ id: "label-1", name: "public", created_at: "" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListAclLabels>)
    retryMock.mockReturnValue({
      isPending: false,
      isError: false,
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useRetryDocument>)
    reindexMock.mockReturnValue({
      isPending: false,
      isError: false,
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useReindexDocument>)
  })

  it("renders the collection prerequisite and empty state", () => {
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByText("Create a collection first")).toBeInTheDocument()
    expect(screen.getByText("No documents yet")).toBeInTheDocument()
  })

  it("renders a loading state", () => {
    documentsMock.mockReturnValue({ isPending: true } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.queryByText("Documents")).not.toBeInTheDocument()
  })

  it("renders an expired-session state", () => {
    documentsMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 401 } },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByText("Session expired")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument()
  })

  it("renders queued and processing documents with semantic status badges", () => {
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          items: [
            { ...document, id: "queued", status: "queued" },
            { ...document, id: "processing", status: "processing" },
          ],
          next_cursor: null,
        },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByText("Queued")).toBeInTheDocument()
    expect(screen.getByText("Processing")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Reindex" })).not.toBeInTheDocument()
  })

  it("shows safe failure details and retry/reindex actions for an editor", () => {
    sessionMock.mockReturnValue({
      isPending: false,
      data: { data: { role: "editor" } },
    } as ReturnType<typeof useGetSession>)
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          items: [
            {
              ...document,
              status: "failed",
              processing: {
                attempt_count: 2,
                failure: {
                  code: "parser.invalid",
                  message: "The source file could not be parsed.",
                },
              },
            },
          ],
          next_cursor: null,
        },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByText("parser.invalid")).toBeInTheDocument()
    expect(screen.getByText("The source file could not be parsed.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Reindex" })).toBeInTheDocument()
  })

  it("calls generated retry and reindex mutations", () => {
    const retry = vi.fn()
    const reindex = vi.fn()
    retryMock.mockReturnValue({
      isPending: false,
      isError: false,
      mutate: retry,
    } as unknown as ReturnType<typeof useRetryDocument>)
    reindexMock.mockReturnValue({
      isPending: false,
      isError: false,
      mutate: reindex,
    } as unknown as ReturnType<typeof useReindexDocument>)
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ ...document, status: "failed" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    fireEvent.click(screen.getByRole("button", { name: "Retry" }))
    fireEvent.click(screen.getByRole("button", { name: "Reindex" }))

    expect(retry).toHaveBeenCalledWith({ documentId: "document-1" }, expect.any(Object))
    expect(reindex).toHaveBeenCalledWith({ documentId: "document-1" }, expect.any(Object))
  })

  it("hides processing actions from viewers", () => {
    sessionMock.mockReturnValue({
      isPending: false,
      data: { data: { role: "viewer" } },
    } as ReturnType<typeof useGetSession>)
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ ...document, status: "ready" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.queryByRole("button", { name: "Reindex" })).not.toBeInTheDocument()
  })

  it("renders forbidden document access", () => {
    documentsMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByText("Documents access restricted")).toBeInTheDocument()
    expect(screen.getByText("Your role cannot view document metadata.")).toBeInTheDocument()
  })

  it("renders safe mutation errors for forbidden and expired sessions", () => {
    retryMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useRetryDocument>)
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ ...document, status: "failed" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    const { unmount } = render(<DocumentsPage />)

    expect(screen.getByText("Your role cannot reprocess this document.")).toBeInTheDocument()
    unmount()

    retryMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 401 } },
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useRetryDocument>)
    render(<DocumentsPage />)

    expect(screen.getByText("Session expired. Sign in again to continue.")).toBeInTheDocument()
  })

  it("disables retry and reindex while a mutation is pending", () => {
    retryMock.mockReturnValue({
      isPending: true,
      isError: false,
      mutate: vi.fn(),
    } as unknown as ReturnType<typeof useRetryDocument>)
    documentsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ ...document, status: "failed" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListDocuments>)

    render(<DocumentsPage />)

    expect(screen.getByRole("button", { name: "Retrying…" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Reindex" })).toBeDisabled()
  })
})
