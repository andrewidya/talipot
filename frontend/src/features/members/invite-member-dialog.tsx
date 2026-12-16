import { zodResolver } from "@hookform/resolvers/zod"
import { useState } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import { CreateInvitationRequestRole, useCreateInvitation } from "@/api/generated"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { queryClient } from "@/lib/query-client"

const schema = z.object({
  email: z.string().email("Enter a valid email."),
  role: z.enum(["admin", "editor", "viewer"]),
})

type Values = z.infer<typeof schema>

export function InviteMemberDialog({ labels, canInviteAdmin }: { labels: string[]; canInviteAdmin: boolean }) {
  const [open, setOpen] = useState(false)
  const [selectedLabels, setSelectedLabels] = useState<string[]>(labels.includes("public") ? ["public"] : labels.slice(0, 1))
  const create = useCreateInvitation()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", role: "editor" },
  })
  const role = useWatch({ control: form.control, name: "role" })
  const inviteUrl = create.data?.data && "invite_url" in create.data.data ? create.data.data.invite_url : undefined

  const submit = (values: Values) => {
    if (selectedLabels.length === 0) return
    create.mutate(
      {
        data: {
          email: values.email,
          role: values.role as CreateInvitationRequestRole,
          acl_roles: selectedLabels,
        },
      },
      {
        onSuccess: async () => {
          await queryClient.invalidateQueries({ queryKey: ["/v1/invitations"] })
        },
      },
    )
  }

  const close = () => {
    setOpen(false)
    create.reset()
    form.reset()
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button>Invite member</Button>} />
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{inviteUrl ? "Invite link created" : "Invite member"}</DialogTitle>
          <DialogDescription>
            {inviteUrl ? "Copy this one-time link and share it securely." : "The link expires after seven days."}
          </DialogDescription>
        </DialogHeader>
        {inviteUrl ? (
          <div className="space-y-3">
            <Input readOnly value={inviteUrl} aria-label="Invitation link" className="font-mono text-xs" />
            <Button className="w-full" onClick={() => void navigator.clipboard.writeText(inviteUrl)}>
              Copy invitation link
            </Button>
          </div>
        ) : (
          <form className="space-y-4" onSubmit={form.handleSubmit(submit)} noValidate>
            {create.isError && <p className="text-sm text-destructive">Unable to create invitation.</p>}
            <div className="space-y-2">
              <Label htmlFor="member-email">Email</Label>
              <Input id="member-email" type="email" {...form.register("email")} />
              {form.formState.errors.email && <p className="text-sm text-destructive">{form.formState.errors.email.message}</p>}
            </div>
            <div className="space-y-2">
              <Label>Role</Label>
              <Select value={role} onValueChange={(value) => form.setValue("role", value as Values["role"])}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {canInviteAdmin && <SelectItem value="admin">Admin</SelectItem>}
                  <SelectItem value="editor">Editor</SelectItem>
                  <SelectItem value="viewer">Viewer</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>ACL labels</Label>
              <div className="space-y-2 rounded-md border border-border p-3">
                {labels.map((label) => (
                  <label key={label} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={selectedLabels.includes(label)}
                      onCheckedChange={(checked) =>
                        setSelectedLabels((current) =>
                          checked ? [...new Set([...current, label])] : current.filter((item) => item !== label),
                        )
                      }
                    />
                    <span className="font-mono">{label}</span>
                  </label>
                ))}
              </div>
              {selectedLabels.length === 0 && <p className="text-sm text-destructive">Select at least one label.</p>}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={close}>Cancel</Button>
              <Button type="submit" disabled={create.isPending || selectedLabels.length === 0}>
                {create.isPending ? "Creating…" : "Create invite link"}
              </Button>
            </DialogFooter>
          </form>
        )}
        {inviteUrl && <DialogFooter><Button onClick={close}>Done</Button></DialogFooter>}
      </DialogContent>
    </Dialog>
  )
}
