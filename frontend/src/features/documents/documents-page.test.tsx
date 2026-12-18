import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useGetSession,
  useListAclLabels,
  useListCollections,
  useListDocuments,
} from "@/api/generated"

import { DocumentsPage } from "./documents-page"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(),
  useListAclLabels: vi.fn(),
  useListCollections: vi.fn(),
  useListDocuments: vi.fn(),
  useUploadDocument: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  useGetDocument: vi.fn(() => ({ isPending: false, isError: false })),
}))

const sessionMock = vi.mocked(useGetSession)
const labelsMock = vi.mocked(useListAclLabels)
const collectionsMock = vi.mocked(useListCollections)
const documentsMock = vi.mocked(useListDocuments)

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
})
