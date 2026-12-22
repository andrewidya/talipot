import { fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useGetDocument,
  useGetDocumentChunk,
  useListDocumentChunks,
  type Chunk,
  type Document,
} from "@/api/generated"

import { DocumentDetailSheet } from "./document-detail-sheet"

vi.mock("@/api/generated", () => ({
  useGetDocument: vi.fn(),
  useGetDocumentChunk: vi.fn(),
  useListDocumentChunks: vi.fn(),
}))

const getDocumentMock = vi.mocked(useGetDocument)
const getChunkMock = vi.mocked(useGetDocumentChunk)
const listChunksMock = vi.mocked(useListDocumentChunks)

const documentFixture: Document = {
  id: "document-1",
  collection_id: "collection-1",
  title: "Operations handbook",
  original_filename: "handbook.md",
  mime_type: "text/markdown",
  size_bytes: 1024,
  content_hash: "a".repeat(64),
  status: "ready",
  allowed_roles: ["engineering"],
  metadata: { source: "internal" },
  created_at: "2026-12-21T00:00:00Z",
  updated_at: "2026-12-21T00:00:00Z",
}

const chunkFixture: Chunk = {
  id: "chunk-1",
  document_id: "document-1",
  chunk_index: 0,
  content: "Keep deployment notes close to the source document.",
  allowed_roles: ["engineering", "admin"],
  page_start: 2,
  page_end: 3,
  heading_path: ["Operations", "Deployment"],
  source_start: 40,
  source_end: 91,
  block_types: ["heading", "paragraph"],
  content_token_count: 12,
  embedding_token_count: 18,
  parser_version: "markdown-1.2",
  chunker_version: "hybrid-1.0",
  content_hash: "b".repeat(64),
  embedding: {
    model: "intfloat/multilingual-e5-small",
    revision: "revision-1",
    dimension: 384,
    prefix: "passage: ",
    token_count: 18,
    input_hash: "c".repeat(64),
  },
}

function queryResult<T>(data: T) {
  return { isPending: false, isError: false, data, refetch: vi.fn() }
}

describe("DocumentDetailSheet chunk inspector", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getDocumentMock.mockReturnValue(
      queryResult({ data: documentFixture, status: 200 }) as unknown as ReturnType<
        typeof useGetDocument
      >,
    )
    listChunksMock.mockReturnValue(
      queryResult({
        data: { items: [chunkFixture], next_cursor: null },
        status: 200,
      }) as unknown as ReturnType<typeof useListDocumentChunks>,
    )
    getChunkMock.mockReturnValue(
      queryResult({ data: chunkFixture, status: 200 }) as unknown as ReturnType<
        typeof useGetDocumentChunk
      >,
    )
  })

  function renderSheet() {
    return render(<DocumentDetailSheet document={documentFixture} open onOpenChange={vi.fn()} />)
  }

  it("renders a loading state while chunks are loading", () => {
    listChunksMock.mockReturnValue({ isPending: true, isError: false } as unknown as ReturnType<
      typeof useListDocumentChunks
    >)

    renderSheet()

    expect(screen.getByText("Chunk inspector")).toBeInTheDocument()
    expect(document.body.querySelector('[data-slot="skeleton"]')).toBeInTheDocument()
  })

  it("renders an explicit empty state", () => {
    listChunksMock.mockReturnValue(
      queryResult({ data: { items: [], next_cursor: null }, status: 200 }) as unknown as ReturnType<
        typeof useListDocumentChunks
      >,
    )

    renderSheet()

    expect(screen.getByText("No visible chunks")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Refresh chunks" })).toBeInTheDocument()
  })

  it("renders a generic error state", () => {
    listChunksMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 500 } },
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useListDocumentChunks>)

    renderSheet()

    expect(screen.getByText("Chunks unavailable")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument()
  })

  it("does not expose ACL-hidden chunks", () => {
    listChunksMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useListDocumentChunks>)

    renderSheet()

    expect(screen.getByText("Chunk access restricted")).toBeInTheDocument()
    expect(screen.queryByText(chunkFixture.content)).not.toBeInTheDocument()
  })

  it("renders populated content and provenance after selecting a chunk", () => {
    renderSheet()

    fireEvent.click(screen.getByRole("button", { name: /Chunk 1/ }))

    expect(screen.getByText(chunkFixture.content)).toBeInTheDocument()
    expect(screen.getByText("Pages 2-3")).toBeInTheDocument()
    expect(screen.getAllByText("Operations / Deployment").length).toBeGreaterThan(0)
    expect(screen.getByText("markdown-1.2")).toBeInTheDocument()
    expect(screen.getByText("hybrid-1.0")).toBeInTheDocument()
    expect(screen.getByText("engineering, admin")).toBeInTheDocument()
    expect(screen.getByText("intfloat/multilingual-e5-small")).toBeInTheDocument()
    expect(screen.getByText("revision-1")).toBeInTheDocument()
    expect(screen.getByText("384")).toBeInTheDocument()
  })

  it("loads the next chunk page from the cursor", async () => {
    const nextChunk = { ...chunkFixture, id: "chunk-2", chunk_index: 1 }
    listChunksMock.mockImplementation((_documentId, params) => {
      const data = params?.cursor
        ? { items: [nextChunk], next_cursor: null }
        : { items: [chunkFixture], next_cursor: "cursor-2" }
      return queryResult({ data, status: 200 }) as unknown as ReturnType<
        typeof useListDocumentChunks
      >
    })

    renderSheet()

    fireEvent.click(screen.getByRole("button", { name: "Load more chunks" }))

    expect(await screen.findByRole("button", { name: /Chunk 2/ })).toBeInTheDocument()
    expect(listChunksMock).toHaveBeenLastCalledWith(
      "document-1",
      { limit: 20, cursor: "cursor-2" },
      expect.anything(),
    )
  })

  it("renders a not-found state when selected chunk is hidden or replaced", () => {
    getChunkMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 404 } },
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useGetDocumentChunk>)

    renderSheet()
    fireEvent.click(screen.getByRole("button", { name: /Chunk 1/ }))

    expect(screen.getByText("Chunk not found or no longer visible")).toBeInTheDocument()
    expect(screen.queryByText(chunkFixture.content)).not.toBeInTheDocument()
  })
})
