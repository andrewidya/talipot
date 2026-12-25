import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useListCollections, useSearchContent } from "@/api/generated"
import { PlaygroundPage } from "./playground-page"

vi.mock("@/api/generated", () => ({
  useListCollections: vi.fn(),
  useSearchContent: vi.fn(),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  })),
}))

const collections = {
  data: {
    data: {
      items: [
        {
          id: "11111111-1111-1111-1111-111111111111",
          name: "Operations",
          chunk_size: 512,
          chunk_overlap: 64,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        },
      ],
      next_cursor: null,
    },
  },
  isError: false,
  isPending: false,
}

const result = {
  chunk_id: "33333333-3333-3333-3333-333333333333",
  document_id: "22222222-2222-2222-2222-222222222222",
  collection_id: "11111111-1111-1111-1111-111111111111",
  document_title: "Incident response",
  chunk_index: 2,
  page_start: 3,
  page_end: 4,
  content: "Restart the service after checking the deployment health.",
  allowed_roles: ["public", "operations"],
  citation: "document:22222222-2222-2222-2222-222222222222#chunk:2",
  final_score: 0.82,
  vector_score: 0.78,
  keyword_score: 0.66,
  rrf_score: 0.03,
  rerank_score: null,
}

function mockSearch(overrides: Record<string, unknown> = {}) {
  vi.mocked(useSearchContent).mockReturnValue({
    isPending: false,
    isError: false,
    isSuccess: false,
    data: undefined,
    error: null,
    mutate: vi.fn(),
    ...overrides,
  } as unknown as ReturnType<typeof useSearchContent>)
}

describe("PlaygroundPage", () => {
  beforeEach(() => {
    vi.mocked(useListCollections).mockReturnValue(
      collections as unknown as ReturnType<typeof useListCollections>,
    )
    mockSearch()
  })

  it("renders the initial empty state and collection controls", () => {
    render(<PlaygroundPage />)

    expect(screen.getByText("Ready when you are")).toBeInTheDocument()
    expect(screen.getByLabelText("Operations")).toBeInTheDocument()
  })

  it("renders loading and slow-search states", async () => {
    mockSearch({ isPending: true })

    render(<PlaygroundPage />)

    expect(screen.getByLabelText("Searching authorized content")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Searching..." })).toBeDisabled()
  })

  it("renders empty, forbidden, and expired-session failures", () => {
    mockSearch({ isSuccess: true, data: { data: { results: [], rerank_applied: false } } })
    const { unmount } = render(<PlaygroundPage />)
    expect(screen.getByText("No authorized matches")).toBeInTheDocument()
    unmount()

    mockSearch({ isError: true, error: { response: { status: 403 } } })
    const forbidden = render(<PlaygroundPage />)
    expect(screen.getByText("Search access restricted")).toBeInTheDocument()
    forbidden.unmount()

    mockSearch({ isError: true, error: { response: { status: 401 } } })
    render(<PlaygroundPage />)
    expect(screen.getByText("Session expired")).toBeInTheDocument()
  })

  it("renders authorized results and score components", () => {
    mockSearch({ isSuccess: true, data: { data: { results: [result], rerank_applied: false } } })

    render(<PlaygroundPage />)

    expect(screen.getByText("Authorized matches")).toBeInTheDocument()
    expect(screen.getByText("Incident response")).toBeInTheDocument()
    expect(screen.getByText(result.content)).toBeInTheDocument()
    expect(screen.getByText("operations")).toBeInTheDocument()
  })

  it("shows the rerank fallback after a reranked request", async () => {
    const user = userEvent.setup()
    const mutate = vi.fn()
    mockSearch({
      isSuccess: true,
      data: { data: { results: [result], rerank_applied: false } },
      mutate,
    })

    render(<PlaygroundPage />)
    await user.type(screen.getByLabelText("Search query"), "incident response")
    await user.click(screen.getByRole("checkbox", { name: "Enable reranking" }))
    await user.click(screen.getByRole("button", { name: "Search authorized content" }))

    expect(mutate).toHaveBeenCalledOnce()
    expect(screen.getByText("Reranking was not applied")).toBeInTheDocument()
  })
})
