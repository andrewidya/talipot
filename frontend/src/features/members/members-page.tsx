import { useState } from "react"

import { useGetSession, useListAclLabels, useListInvitations, useListMembers, useRemoveMember, useRevokeInvitation, type Invitation, type Member } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { InviteMemberDialog } from "@/features/members/invite-member-dialog"
import { MemberAccessDialog } from "@/features/members/member-access-dialog"
import { MemberTable } from "@/features/members/member-table"
import { queryClient } from "@/lib/query-client"

export function MembersPage() {
  const membersQuery = useListMembers(undefined, { query: { retry: false } })
  const labelsQuery = useListAclLabels({ query: { retry: false } })
  const session = useGetSession()
  const currentRole = session.data?.data && "role" in session.data.data ? session.data.data.role : undefined
  const canManage = currentRole === "owner" || currentRole === "admin"
  const invitationsQuery = useListInvitations(undefined, { query: { enabled: canManage, retry: false } })
  const revoke = useRevokeInvitation()
  const remove = useRemoveMember()
  const [editing, setEditing] = useState<Member | null>(null)
  const [removing, setRemoving] = useState<Member | null>(null)
  const [revoking, setRevoking] = useState<Invitation | null>(null)
  const members = membersQuery.data?.data && "items" in membersQuery.data.data ? membersQuery.data.data.items : []
  const labels = labelsQuery.data?.data && "items" in labelsQuery.data.data ? labelsQuery.data.data.items.map((item) => item.name) : []
  const invitations = invitationsQuery.data?.data && "items" in invitationsQuery.data.data ? invitationsQuery.data.data.items : []
  const memberErrorStatus = membersQuery.error?.response?.status

  if (membersQuery.isPending || labelsQuery.isPending) {
    return <main className="space-y-6 p-6"><Skeleton className="h-12 w-56" /><Skeleton className="h-64 w-full" /></main>
  }

  if (membersQuery.isError || labelsQuery.isError) {
    return (
      <main className="p-6">
        <Alert variant="destructive">
          <AlertTitle>{memberErrorStatus === 403 ? "Members access restricted" : "Members unavailable"}</AlertTitle>
          <AlertDescription>{memberErrorStatus === 403 ? "Only workspace owners and admins can view members." : "We could not load workspace members. Try again."}</AlertDescription>
        </Alert>
      </main>
    )
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm text-muted-foreground">Workspace access</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Members</h1>
          <p className="mt-2 max-w-xl text-sm text-muted-foreground">Manage roles and ACL labels without weakening tenant boundaries.</p>
        </div>
        {canManage && <InviteMemberDialog labels={labels} canInviteAdmin={currentRole === "owner"} />}
      </header>

      {members.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-10 text-center">
          <h2 className="font-medium">No members yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">Invite the first teammate to this workspace.</p>
        </div>
      ) : (
        <MemberTable members={members} currentRole={currentRole} onEdit={setEditing} onRemove={setRemoving} />
      )}

      {canManage && invitationsQuery.isError && (
        <Alert variant="destructive"><AlertTitle>Invitations unavailable</AlertTitle><AlertDescription>We could not load pending invitations.</AlertDescription></Alert>
      )}

      {invitations.length > 0 && (
        <section className="rounded-xl border border-border/70 bg-card p-5">
          <div className="flex items-center justify-between gap-4">
            <div><h2 className="font-medium">Pending invitations</h2><p className="text-sm text-muted-foreground">One-time links waiting for acceptance.</p></div>
            <Badge variant="secondary">{invitations.length}</Badge>
          </div>
          <div className="mt-4 divide-y divide-border">
            {invitations.map((invitation) => (
              <div key={invitation.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div><div className="font-medium">{invitation.email}</div><div className="font-mono text-xs text-muted-foreground">{invitation.role} · {invitation.acl_roles.join(", ")}</div></div>
                <Button variant="outline" size="sm" disabled={revoke.isPending} onClick={() => setRevoking(invitation)}>Revoke</Button>
              </div>
            ))}
          </div>
        </section>
      )}

      <MemberAccessDialog key={editing?.user.id ?? "none"} member={editing} labels={labels} onClose={() => setEditing(null)} />
      {removing && (
        <Dialog open onOpenChange={(open) => !open && setRemoving(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Remove {removing.user.email}?</DialogTitle>
              <DialogDescription>Their active sessions will be revoked immediately.</DialogDescription>
            </DialogHeader>
            {remove.isError && <p className="text-sm text-destructive">Unable to remove this member.</p>}
            <DialogFooter>
              <Button variant="outline" onClick={() => setRemoving(null)}>Cancel</Button>
              <Button
                variant="destructive"
                disabled={remove.isPending}
                onClick={() =>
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
              >
                {remove.isPending ? "Removing…" : "Remove member"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
      {revoking && (
        <Dialog open onOpenChange={(open) => !open && setRevoking(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Revoke invitation for {revoking.email}?</DialogTitle>
              <DialogDescription>This one-time link will stop working immediately.</DialogDescription>
            </DialogHeader>
            {revoke.isError && <p className="text-sm text-destructive">Unable to revoke this invitation.</p>}
            <DialogFooter>
              <Button variant="outline" onClick={() => setRevoking(null)}>Cancel</Button>
              <Button
                variant="destructive"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate({ identifier: revoking.id }, { onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["/v1/invitations"] }); setRevoking(null) } })}
              >
                {revoke.isPending ? "Revoking…" : "Revoke invitation"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </main>
  )
}
