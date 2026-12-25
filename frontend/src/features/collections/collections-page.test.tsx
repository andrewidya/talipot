import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useCreateCollection,
  useDeleteCollection,
  useGetSession,
  useListCollections,
  useUpdateCollection,
} from "@/api/generated"

import { CollectionsPage } from "./collections-page"

vi.mock("@/api/generated", () => ({
  useCreateCollection: vi.fn(),
  useDeleteCollection: vi.fn(),
  useGetSession: vi.fn(),
  useGetObservabilitySummary: vi.fn(() => ({
    isPending: false,
    isError: false,
    data: { data: { generated_at: "2026-01-01T00:00:00Z" } },
  })),
  useListCollections: vi.fn(),
  useUpdateCollection: vi.fn(),
}))

const sessionMock = vi.mocked(useGetSession)
const collectionsMock = vi.mocked(useListCollections)

describe("CollectionsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionMock.mockReturnValue({
      isPending: false,
      data: { data: { role: "owner" } },
    } as ReturnType<typeof useGetSession>)
    vi.mocked(useCreateCollection).mockReturnValue({ isPending: false, isError: false } as never)
    vi.mocked(useUpdateCollection).mockReturnValue({ isPending: false, isError: false } as never)
    vi.mocked(useDeleteCollection).mockReturnValue({ isPending: false, isError: false } as never)
  })

  it("renders the empty state", () => {
    collectionsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListCollections>)

    render(<CollectionsPage />)

    expect(screen.getByText("No collections yet")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Create the first collection" })).toBeInTheDocument()
  })

  it("renders a forbidden error", () => {
    collectionsMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 403 } },
    } as ReturnType<typeof useListCollections>)

    render(<CollectionsPage />)

    expect(screen.getByText("Collections access restricted")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument()
  })

  it("renders a session error with retry", () => {
    sessionMock.mockReturnValue({
      isPending: false,
      isError: true,
      error: { response: { status: 401 } },
    } as ReturnType<typeof useGetSession>)
    collectionsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListCollections>)

    render(<CollectionsPage />)

    expect(screen.getByText("Session expired")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument()
  })
})
