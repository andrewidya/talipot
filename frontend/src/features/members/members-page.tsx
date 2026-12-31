import { useState } from "react"

import {
  useGetSession,
  useListAclLabels,
  useListInvitations,
  useListMembers,
  useRemoveMember,
  useRevokeInvitation,
  type Invitation,
  type Member,
  type Role,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { InviteMemberDialog } from "@/features/members/invite-member-dialog"
import { MemberAccessDialog } from "@/features/members/member-access-dialog"
import { MemberTable } from "@/features/members/member-table"
import { IssuePasswordResetDialog } from "@/features/members/issue-password-reset-dialog"
import { queryClient } from "@/lib/query-client"

function getSessionRole(data: unknown): Role | undefined {
  if (!data || typeof data !== "object" || !("role" in data)) return undefined
  const role = data.role
  return role === "owner" || role === "admin" || role === "editor" || role === "viewer"
    ? role
    : undefined
}

function getItems<T>(data: unknown): T[] {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return data.items as T[]
}

function canManageMembers(role?: Role): boolean {
  return role === "owner" || role === "admin"
}

function isMembersLoading(membersPending: boolean, labelsPending: boolean): boolean {
  return membersPending || labelsPending
}

function hasMembersLoadError(membersError: boolean, labelsError: boolean): boolean {
  return membersError || labelsError
}

function MembersLoadingState() {
  return (
    <main className="space-y-6 p-6">
      <Skeleton className="h-12 w-56" />
      <Skeleton className="h-64 w-full" />
    </main>
  )
}

function MembersErrorState({ isForbidden }: { isForbidden: boolean }) {
  return (
    <main className="p-6">
      <Alert variant="destructive">
        <AlertTitle>{isForbidden ? "Members access restricted" : "Members unavailable"}</AlertTitle>
        <AlertDescription>
          {isForbidden
            ? "Only workspace owners and admins can view members."
            : "We could not load workspace members. Try again."}
        </AlertDescription>
      </Alert>
    </main>
  )
}

function MembersHeader({
  labels,
  canManage,
  currentRole,
}: {
  labels: string[]
  canManage: boolean
  currentRole?: Role
}) {
  return (
    <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p className="text-sm text-muted-foreground">Workspace access</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Members</h1>
        <p className="mt-2 max-w-xl text-sm text-muted-foreground">
          Manage roles and ACL labels without weakening tenant boundaries.
        </p>
      </div>
      {canManage && <InviteMemberDialog labels={labels} canInviteAdmin={currentRole === "owner"} />}
    </header>
  )
}

function PendingInvitations({
  invitations,
  isRevoking,
  onSelect,
  onReset,
  canIssueReset,
}: {
  invitations: Invitation[]
  isRevoking: boolean
  onSelect: (invitation: Invitation) => void
  onReset: (invitation: Invitation) => void
  canIssueReset: boolean
}) {
  if (invitations.length === 0) return null

  return (
    <section className="rounded-xl border border-border/70 bg-card p-5">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="font-medium">Pending invitations</h2>
          <p className="text-sm text-muted-foreground">One-time links waiting for acceptance.</p>
        </div>
        <Badge variant="secondary">{invitations.length}</Badge>
      </div>
      <div className="mt-4 divide-y divide-border">
        {invitations.map((invitation) => (
          <div
            key={invitation.id}
            className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
          >
            <div>
              <div className="font-medium">{invitation.email}</div>
              <div className="font-mono text-xs text-muted-foreground">
                {invitation.role} · {invitation.acl_roles.join(", ")}
              </div>
            </div>
            <div className="flex gap-2">
              {canIssueReset && (
                <Button variant="outline" size="sm" onClick={() => onReset(invitation)}>
                  Issue reset
                </Button>
              )}
              <Button
                variant="outline"
                size="sm"
                disabled={isRevoking}
                onClick={() => onSelect(invitation)}
              >
                Revoke
              </Button>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

function RemoveMemberDialog({
  member,
  isPending,
  isError,
  onClose,
  onConfirm,
}: {
  member: Member | null
  isPending: boolean
  isError: boolean
  onClose: () => void
  onConfirm: () => void
}) {
  if (!member) return null

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Remove {member.user.email}?</DialogTitle>
          <DialogDescription>Their active sessions will be revoked immediately.</DialogDescription>
        </DialogHeader>
        {isError && <p className="text-sm text-destructive">Unable to remove this member.</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="destructive" disabled={isPending} onClick={onConfirm}>
            {isPending ? "Removing…" : "Remove member"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function RevokeInvitationDialog({
  invitation,
  isPending,
  isError,
  onClose,
  onConfirm,
}: {
  invitation: Invitation | null
  isPending: boolean
  isError: boolean
  onClose: () => void
  onConfirm: () => void
}) {
  if (!invitation) return null

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Revoke invitation for {invitation.email}?</DialogTitle>
          <DialogDescription>This one-time link will stop working immediately.</DialogDescription>
        </DialogHeader>
        {isError && <p className="text-sm text-destructive">Unable to revoke this invitation.</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="destructive" disabled={isPending} onClick={onConfirm}>
            {isPending ? "Revoking…" : "Revoke invitation"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function MemberCollection({
  members,
  currentRole,
  onEdit,
  onRemove,
  onReset,
}: {
  members: Member[]
  currentRole?: Role
  onEdit: (member: Member) => void
  onRemove: (member: Member) => void
  onReset: (member: Member) => void
}) {
  if (members.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border p-10 text-center">
        <h2 className="font-medium">No members yet</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Invite the first teammate to this workspace.
        </p>
      </div>
    )
  }

  return (
    <MemberTable
      members={members}
      currentRole={currentRole}
      onEdit={onEdit}
      onRemove={onRemove}
      onReset={onReset}
    />
  )
}

function InvitationLoadError({ visible }: { visible: boolean }) {
  if (!visible) return null
  return (
    <Alert variant="destructive">
      <AlertTitle>Invitations unavailable</AlertTitle>
      <AlertDescription>We could not load pending invitations.</AlertDescription>
    </Alert>
  )
}

type MembersContentProps = {
  members: Member[]
  labels: string[]
  invitations: Invitation[]
  invitationsError: boolean
  currentRole?: Role
}

function MembersContent({
  members,
  labels,
  invitations,
  invitationsError,
  currentRole,
}: MembersContentProps) {
  const canManage = canManageMembers(currentRole)
  const revoke = useRevokeInvitation()
  const remove = useRemoveMember()
  const [editing, setEditing] = useState<Member | null>(null)
  const [removing, setRemoving] = useState<Member | null>(null)
  const [revoking, setRevoking] = useState<Invitation | null>(null)
  const [resetMember, setResetMember] = useState<Member | null>(null)
  const [resetInvitation, setResetInvitation] = useState<Invitation | null>(null)

  const removeMember = () => {
    if (!removing) return
    remove.mutate(
      { userId: removing.user.id },
      {
        onSuccess: async () => {
          await queryClient.invalidateQueries({ queryKey: ["/v1/members"] })
          setRemoving(null)
        },
      },
    )
  }

  const revokeInvitation = () => {
    if (!revoking) return
    revoke.mutate(
      { identifier: revoking.id },
      {
        onSuccess: async () => {
          await queryClient.invalidateQueries({ queryKey: ["/v1/invitations"] })
          setRevoking(null)
        },
      },
    )
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <MembersHeader labels={labels} canManage={canManage} currentRole={currentRole} />
      <MemberCollection
        members={members}
        currentRole={currentRole}
        onEdit={setEditing}
        onRemove={setRemoving}
        onReset={setResetMember}
      />
      <InvitationLoadError visible={canManage && invitationsError} />
      <PendingInvitations
        invitations={invitations}
        isRevoking={revoke.isPending}
        onSelect={setRevoking}
        onReset={setResetInvitation}
        canIssueReset={currentRole === "owner"}
      />
      <MemberAccessDialog
        key={editing?.user.id ?? "none"}
        member={editing}
        labels={labels}
        currentRole={currentRole}
        onClose={() => setEditing(null)}
      />
      <RemoveMemberDialog
        member={removing}
        isPending={remove.isPending}
        isError={remove.isError}
        onClose={() => setRemoving(null)}
        onConfirm={removeMember}
      />
      <RevokeInvitationDialog
        invitation={revoking}
        isPending={revoke.isPending}
        isError={revoke.isError}
        onClose={() => setRevoking(null)}
        onConfirm={revokeInvitation}
      />
      <IssuePasswordResetDialog
        key={resetMember?.user.id ?? resetInvitation?.id ?? "password-reset"}
        member={resetMember}
        invitation={resetInvitation}
        onClose={() => {
          setResetMember(null)
          setResetInvitation(null)
        }}
      />
    </main>
  )
}

export function MembersPage() {
  const membersQuery = useListMembers(undefined, { query: { retry: false } })
  const labelsQuery = useListAclLabels({ query: { retry: false } })
  const session = useGetSession()
  const currentRole = getSessionRole(session.data?.data)
  const canManage = canManageMembers(currentRole)
  const invitationsQuery = useListInvitations(undefined, {
    query: { enabled: canManage, retry: false },
  })
  const members = getItems<Member>(membersQuery.data?.data)
  const labels = getItems<{ name: string }>(labelsQuery.data?.data).map((item) => item.name)
  const invitations = getItems<Invitation>(invitationsQuery.data?.data)

  if (isMembersLoading(membersQuery.isPending, labelsQuery.isPending)) {
    return <MembersLoadingState />
  }

  if (hasMembersLoadError(membersQuery.isError, labelsQuery.isError)) {
    return <MembersErrorState isForbidden={membersQuery.error?.response?.status === 403} />
  }

  return (
    <MembersContent
      members={members}
      labels={labels}
      invitations={invitations}
      invitationsError={invitationsQuery.isError}
      currentRole={currentRole}
    />
  )
}
