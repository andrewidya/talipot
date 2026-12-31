import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import {
  useGetSession,
  useListAclLabels,
  useListInvitations,
  useListMembers,
  useRevokeInvitation,
} from "@/api/generated"

import { MembersPage } from "./members-page"
import { canEditMemberRole, rolesForPrincipal } from "./member-roles"

vi.mock("@/api/generated", () => ({
  useGetSession: vi.fn(),
  useListAclLabels: vi.fn(),
  useListInvitations: vi.fn(),
  useListMembers: vi.fn(),
  useRevokeInvitation: vi.fn(),
  useIssueInvitationPasswordReset: vi.fn(() => ({
    isPending: false,
    isError: false,
    mutate: vi.fn(),
    reset: vi.fn(),
  })),
  useIssueMemberPasswordReset: vi.fn(() => ({
    isPending: false,
    isError: false,
    mutate: vi.fn(),
    reset: vi.fn(),
  })),
  useCreateInvitation: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  useUpdateMember: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  useRemoveMember: vi.fn(() => ({ isPending: false, isError: false, mutate: vi.fn() })),
  UpdateMemberRequestRole: { admin: "admin", editor: "editor", viewer: "viewer" },
}))

const membersMock = vi.mocked(useListMembers)
const labelsMock = vi.mocked(useListAclLabels)
const invitationsMock = vi.mocked(useListInvitations)
const sessionMock = vi.mocked(useGetSession)
const revokeMock = vi.mocked(useRevokeInvitation)

function renderPage() {
  return render(
    <MemoryRouter>
      <MembersPage />
    </MemoryRouter>,
  )
}

describe("MembersPage", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionMock.mockReturnValue({ data: { data: { role: "owner" } } } as ReturnType<
      typeof useGetSession
    >)
    revokeMock.mockReturnValue({ isPending: false, mutate: vi.fn() } as unknown as ReturnType<
      typeof useRevokeInvitation
    >)
    labelsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: { items: [{ id: "1", name: "public", created_at: "" }], next_cursor: null },
        status: 200,
      },
    } as ReturnType<typeof useListAclLabels>)
    invitationsMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListInvitations>)
  })

  it("renders loading state", () => {
    membersMock.mockReturnValue({ isPending: true } as ReturnType<typeof useListMembers>)
    renderPage()
    expect(screen.queryByText("Members")).not.toBeInTheDocument()
  })

  it("renders an empty state", () => {
    membersMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: { data: { items: [], next_cursor: null }, status: 200 },
    } as ReturnType<typeof useListMembers>)
    renderPage()
    expect(screen.getByText("No members yet")).toBeInTheDocument()
  })

  it("renders an error state", () => {
    membersMock.mockReturnValue({ isPending: false, isError: true } as ReturnType<
      typeof useListMembers
    >)
    renderPage()
    expect(screen.getByText("Members unavailable")).toBeInTheDocument()
  })

  it("protects the last owner actions", () => {
    membersMock.mockReturnValue({
      isPending: false,
      isError: false,
      data: {
        data: {
          items: [
            {
              user: { id: "owner-1", email: "owner@example.com", display_name: "Owner" },
              role: "owner",
              acl_roles: ["public"],
              created_at: "2026-12-16T00:00:00Z",
            },
          ],
          next_cursor: null,
        },
        status: 200,
      },
    } as ReturnType<typeof useListMembers>)
    renderPage()
    expect(screen.getByRole("button", { name: "Edit owner@example.com" })).not.toBeDisabled()
    expect(screen.getByRole("button", { name: "Remove owner@example.com" })).toBeDisabled()
  })

  it("does not offer admin grants to an admin principal", () => {
    expect(rolesForPrincipal("admin")).toEqual(["editor", "viewer"])
  })

  it("allows an admin to edit another admin's ACL without changing role", () => {
    expect(canEditMemberRole("admin", "admin")).toBe(false)
    expect(canEditMemberRole("admin", "editor")).toBe(true)
  })
})
