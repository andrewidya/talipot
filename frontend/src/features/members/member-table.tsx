import { KeyRound, MoreHorizontal, ShieldAlert } from "lucide-react"

import type { Member, Role } from "@/api/generated"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

type MemberTableProps = {
  members: Member[]
  onEdit: (member: Member) => void
  onRemove: (member: Member) => void
  onReset: (member: Member) => void
  currentRole?: Role
}

function removeTitle(isLastOwner: boolean, cannotManageOwner: boolean): string {
  if (isLastOwner) return "The workspace must keep one owner"
  if (cannotManageOwner) return "Only an owner can manage owners"
  return "Remove member"
}

export function MemberTable({ members, onEdit, onRemove, onReset, currentRole }: MemberTableProps) {
  const ownerCount = members.filter((member) => member.role === "owner").length
  return (
    <div className="overflow-hidden rounded-xl border border-border/70 bg-card">
      <Table>
        <caption className="sr-only">Workspace members</caption>
        <TableHeader>
          <TableRow>
            <TableHead>Member</TableHead>
            <TableHead>Role</TableHead>
            <TableHead>ACL labels</TableHead>
            <TableHead className="w-28 text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {members.map((member) => {
            const isLastOwner = member.role === "owner" && ownerCount === 1
            const cannotManageOwner = member.role === "owner" && currentRole !== "owner"
            const roleRank = { viewer: 1, editor: 2, admin: 3, owner: 4 } as const
            const canReset =
              (currentRole === "owner" || currentRole === "admin") &&
              member.role !== "owner" &&
              currentRole !== undefined &&
              roleRank[member.role] < roleRank[currentRole]
            return (
              <TableRow key={member.user.id}>
                <TableCell>
                  <div className="font-medium">{member.user.display_name}</div>
                  <div className="font-mono text-xs text-muted-foreground">{member.user.email}</div>
                </TableCell>
                <TableCell>
                  <Badge variant={member.role === "owner" ? "default" : "secondary"}>
                    {member.role}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex flex-wrap gap-1">
                    {member.acl_roles.map((label) => (
                      <Badge key={label} variant="outline" className="font-mono text-xs">
                        {label}
                      </Badge>
                    ))}
                  </div>
                </TableCell>
                <TableCell className="text-right">
                  <div className="flex justify-end gap-1">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Issue password reset for ${member.user.email}`}
                      disabled={!canReset}
                      title={canReset ? "Issue password reset" : "Target role is not eligible"}
                      onClick={() => onReset(member)}
                    >
                      <KeyRound />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Edit ${member.user.email}`}
                      disabled={cannotManageOwner}
                      title={cannotManageOwner ? "Only an owner can manage owners" : "Edit access"}
                      onClick={() => onEdit(member)}
                    >
                      {isLastOwner ? <ShieldAlert /> : <MoreHorizontal />}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove ${member.user.email}`}
                      disabled={isLastOwner || cannotManageOwner}
                      title={removeTitle(isLastOwner, cannotManageOwner)}
                      onClick={() => onRemove(member)}
                    >
                      <span aria-hidden="true" className="text-lg leading-none">
                        −
                      </span>
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
