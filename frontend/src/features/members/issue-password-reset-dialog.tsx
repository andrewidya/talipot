import { useState } from "react"

import {
  useIssueInvitationPasswordReset,
  useIssueMemberPasswordReset,
  type Invitation,
  type Member,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

type IssuePasswordResetDialogProps = {
  member: Member | null
  invitation: Invitation | null
  onClose: () => void
}

function getResetUrl(response: unknown): string | null {
  if (!response || typeof response !== "object" || !("data" in response)) return null
  const data = response.data
  if (!data || typeof data !== "object" || !("reset_url" in data)) return null
  return typeof data.reset_url === "string" ? data.reset_url : null
}

function errorMessage(error: unknown): string {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return "The reset link could not be issued."
  }
  const response = error.response
  const status =
    response && typeof response === "object" && "status" in response
      ? Number(response.status)
      : undefined
  if (status === 401) return "Your session expired. Sign in again."
  if (status === 403) return "This issuance is not permitted or the password was rejected."
  if (status === 404) return "The selected target is no longer available."
  if (status === 429) return "Too many attempts. Wait before trying again."
  return "The reset link could not be issued."
}

export function IssuePasswordResetDialog({
  member,
  invitation,
  onClose,
}: IssuePasswordResetDialogProps) {
  const [currentPassword, setCurrentPassword] = useState("")
  const [resetUrl, setResetUrl] = useState<string | null>(null)
  const memberReset = useIssueMemberPasswordReset()
  const invitationReset = useIssueInvitationPasswordReset()
  const mutation = member ? memberReset : invitationReset

  const issue = () => {
    if (!currentPassword) return
    if (member) {
      memberReset.mutate(
        { userId: member.user.id, data: { current_password: currentPassword } },
        { onSuccess: (response) => setResetUrl(getResetUrl(response)) },
      )
    } else if (invitation) {
      invitationReset.mutate(
        { identifier: invitation.id, data: { current_password: currentPassword } },
        { onSuccess: (response) => setResetUrl(getResetUrl(response)) },
      )
    }
  }

  const close = () => {
    setCurrentPassword("")
    setResetUrl(null)
    memberReset.reset()
    invitationReset.reset()
    onClose()
  }

  return (
    <Dialog open={Boolean(member || invitation)} onOpenChange={(open) => !open && close()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {resetUrl
              ? "Reset link ready"
              : `Issue a reset link for ${member?.user.email ?? invitation?.email}`}
          </DialogTitle>
          <DialogDescription>
            {resetUrl
              ? "Copy this link now. It is shown only once and expires in 15 minutes."
              : "Re-enter your current password to authorize this one-time link."}
          </DialogDescription>
        </DialogHeader>
        {resetUrl ? (
          <div className="space-y-2">
            <Label htmlFor="reset-link">One-time reset link</Label>
            <Input id="reset-link" readOnly value={resetUrl} className="font-mono text-xs" />
            <Button variant="outline" onClick={() => void navigator.clipboard.writeText(resetUrl)}>
              Copy link
            </Button>
          </div>
        ) : (
          <div className="space-y-2">
            {mutation.isError && (
              <Alert variant="destructive">
                <AlertTitle>Unable to issue reset link</AlertTitle>
                <AlertDescription>{errorMessage(mutation.error)}</AlertDescription>
              </Alert>
            )}
            <Label htmlFor="issuer-current-password">Your current password</Label>
            <Input
              id="issuer-current-password"
              type="password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
            />
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={close}>
            {resetUrl ? "Done" : "Cancel"}
          </Button>
          {!resetUrl && (
            <Button disabled={!currentPassword || mutation.isPending} onClick={issue}>
              {mutation.isPending ? "Verifying…" : "Issue link"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
