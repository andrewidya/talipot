import { useState } from "react"

import type { Member, Role, UpdateMemberRequestRole } from "@/api/generated"
import { useUpdateMember } from "@/api/generated"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { queryClient } from "@/lib/query-client"
import { canEditMemberRole, rolesForPrincipal } from "./member-roles"

type MemberAccessDialogProps = {
  member: Member | null
  labels: string[]
  currentRole?: Role
  onClose: () => void
}

type RoleControlProps = {
  memberRole: Role
  canEditRole: boolean
  role: UpdateMemberRequestRole | undefined
  currentRole?: Role
  onRoleChange: (value: UpdateMemberRequestRole | null) => void
}

function RoleControl({
  memberRole,
  canEditRole,
  role,
  currentRole,
  onRoleChange,
}: RoleControlProps) {
  if (!canEditRole) {
    return (
      <p className="rounded-md border border-border bg-muted px-3 py-2 text-sm font-medium">
        {memberRole} (managed separately)
      </p>
    )
  }

  return (
    <Select value={role} onValueChange={onRoleChange}>
      <SelectTrigger className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {rolesForPrincipal(currentRole).map((value) => (
          <SelectItem key={value} value={value}>
            {value}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

function AclLabelSelector({
  labels,
  selectedLabels,
  onToggleLabel,
}: {
  labels: string[]
  selectedLabels: string[]
  onToggleLabel: (label: string, checked: boolean) => void
}) {
  return (
    <div className="space-y-2 rounded-md border border-border p-3">
      {labels.map((label) => (
        <label key={label} className="flex items-center gap-2 text-sm">
          <Checkbox
            checked={selectedLabels.includes(label)}
            onCheckedChange={(checked) => onToggleLabel(label, checked === true)}
          />
          <span className="font-mono">{label}</span>
        </label>
      ))}
    </div>
  )
}

function MemberAccessForm({
  member,
  labels,
  currentRole,
  onClose,
}: Omit<MemberAccessDialogProps, "member"> & { member: Member }) {
  const update = useUpdateMember()
  const [role, setRole] = useState<UpdateMemberRequestRole | undefined>(
    member.role === "owner" ? undefined : member.role,
  )
  const [selectedLabels, setSelectedLabels] = useState<string[]>(member.acl_roles)

  const canEditRole = canEditMemberRole(currentRole, member.role)
  const toggleLabel = (label: string, checked: boolean) => {
    setSelectedLabels((current) =>
      checked ? [...new Set([...current, label])] : current.filter((item) => item !== label),
    )
  }
  const handleRoleChange = (value: UpdateMemberRequestRole | null) => {
    if (value) setRole(value)
  }
  const submit = () => {
    const data = canEditRole ? { role, acl_roles: selectedLabels } : { acl_roles: selectedLabels }
    update.mutate(
      { userId: member.user.id, data },
      {
        onSuccess: async () => {
          await queryClient.invalidateQueries({ queryKey: ["/v1/members"] })
          onClose()
        },
      },
    )
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit access</DialogTitle>
          <DialogDescription>{member.user.email}</DialogDescription>
        </DialogHeader>
        {update.isError && (
          <p className="text-sm text-destructive">Unable to update member access.</p>
        )}
        <div className="space-y-4">
          <div className="space-y-2">
            <Label>Role</Label>
            <RoleControl
              memberRole={member.role}
              canEditRole={canEditRole}
              role={role}
              currentRole={currentRole}
              onRoleChange={handleRoleChange}
            />
          </div>
          <div className="space-y-2">
            <Label>ACL labels</Label>
            <AclLabelSelector
              labels={labels}
              selectedLabels={selectedLabels}
              onToggleLabel={toggleLabel}
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={update.isPending || selectedLabels.length === 0} onClick={submit}>
            {update.isPending ? "Saving…" : "Save access"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function MemberAccessDialog(props: MemberAccessDialogProps) {
  if (!props.member) return null
  return <MemberAccessForm {...props} member={props.member} />
}
