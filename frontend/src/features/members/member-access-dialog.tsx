import { useState } from "react"

import type { Member, UpdateMemberRequestRole } from "@/api/generated"
import { UpdateMemberRequestRole as RoleValues, useUpdateMember } from "@/api/generated"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { queryClient } from "@/lib/query-client"

export function MemberAccessDialog({ member, labels, onClose }: { member: Member | null; labels: string[]; onClose: () => void }) {
  const update = useUpdateMember()
  const [role, setRole] = useState<UpdateMemberRequestRole | undefined>(member?.role === "owner" ? undefined : member?.role ?? "editor")
  const [selectedLabels, setSelectedLabels] = useState<string[]>(member?.acl_roles ?? [])

  if (!member) return null
  const submit = () => {
    update.mutate(
      { userId: member.user.id, data: { role, acl_roles: selectedLabels } },
      {
        onSuccess: async () => {
          await queryClient.invalidateQueries({ queryKey: ["/v1/members"] })
          onClose()
        },
      },
    )
  }

  return (
    <Dialog open={Boolean(member)} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit access</DialogTitle>
          <DialogDescription>{member.user.email}</DialogDescription>
        </DialogHeader>
        {update.isError && <p className="text-sm text-destructive">Unable to update member access.</p>}
        <div className="space-y-4">
          <div className="space-y-2">
            <Label>Role</Label>
            {member.role === "owner" ? (
              <p className="rounded-md border border-border bg-muted px-3 py-2 text-sm font-medium">owner (managed separately)</p>
            ) : (
              <Select value={role} onValueChange={(value) => setRole(value as UpdateMemberRequestRole)}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {Object.values(RoleValues).map((value) => (
                    <SelectItem key={value} value={value}>{value}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </div>
          <div className="space-y-2">
            <Label>ACL labels</Label>
            <div className="space-y-2 rounded-md border border-border p-3">
              {labels.map((label) => (
                <label key={label} className="flex items-center gap-2 text-sm">
                  <Checkbox
                    checked={selectedLabels.includes(label)}
                    onCheckedChange={(checked) =>
                      setSelectedLabels((current) => checked ? [...new Set([...current, label])] : current.filter((item) => item !== label))
                    }
                  />
                  <span className="font-mono">{label}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button disabled={update.isPending || selectedLabels.length === 0} onClick={submit}>
            {update.isPending ? "Saving…" : "Save access"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
