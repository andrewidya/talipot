import { zodResolver } from "@hookform/resolvers/zod"
import { useEffect } from "react"
import { useForm, type UseFormReturn } from "react-hook-form"
import { useNavigate, useParams } from "react-router"
import { z } from "zod"

import { useAcceptInvitation, usePreviewInvitation, type InvitationPreview } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { clearSessionState } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"

const invitationSchema = z.object({
  email: z.string().email("Enter the invited email address."),
  display_name: z.string().min(1, "Enter your name.").max(120),
  password: z.string().min(12, "Use at least 12 characters."),
})

type InvitationValues = z.infer<typeof invitationSchema>

type InvitationFormProps = {
  token: string
  invitation: InvitationPreview
  form: UseFormReturn<InvitationValues>
  accept: ReturnType<typeof useAcceptInvitation>
}

function InvitationForm({ token, form, accept }: InvitationFormProps) {
  return (
    <form
      className="space-y-5"
      noValidate
      onSubmit={form.handleSubmit((values) => accept.mutate({ token, data: values }))}
    >
      {accept.isError && (
        <Alert variant="destructive">
          <AlertTitle>Could not accept invitation</AlertTitle>
          <AlertDescription>Check the invited email and try again.</AlertDescription>
        </Alert>
      )}
      <div className="space-y-2">
        <Label htmlFor="invite-email">Invited email</Label>
        <Input id="invite-email" type="email" autoComplete="email" {...form.register("email")} />
        {form.formState.errors.email && (
          <p className="text-sm text-destructive">{form.formState.errors.email.message}</p>
        )}
      </div>
      <div className="space-y-2">
        <Label htmlFor="display-name">Your name</Label>
        <Input id="display-name" autoComplete="name" {...form.register("display_name")} />
        {form.formState.errors.display_name && (
          <p className="text-sm text-destructive">{form.formState.errors.display_name.message}</p>
        )}
      </div>
      <div className="space-y-2">
        <Label htmlFor="invite-password">Password</Label>
        <Input
          id="invite-password"
          type="password"
          autoComplete="new-password"
          {...form.register("password")}
        />
        {form.formState.errors.password && (
          <p className="text-sm text-destructive">{form.formState.errors.password.message}</p>
        )}
      </div>
      <Button className="w-full" type="submit" disabled={accept.isPending}>
        {accept.isPending ? "Accepting…" : "Accept invitation"}
      </Button>
    </form>
  )
}

function InvitationCard({ invitation, form, accept, token }: InvitationFormProps) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <Card className="w-full max-w-lg border-border/70 shadow-sm">
        <CardHeader>
          <p className="text-sm font-semibold tracking-tight text-primary">Talipot RAG</p>
          <CardTitle className="text-2xl tracking-tight">
            Join {invitation.workspace.name}
          </CardTitle>
          <CardDescription>
            You were invited as <strong>{invitation.role}</strong> with access to{" "}
            {invitation.acl_roles.join(", ")}.
            <span className="mt-1 block text-xs">
              Invitation expires {new Date(invitation.expires_at).toLocaleString()}.
            </span>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <InvitationForm token={token} invitation={invitation} form={form} accept={accept} />
        </CardContent>
      </Card>
    </main>
  )
}

function InvitationUnavailable() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <Alert variant="destructive" className="max-w-md">
        <AlertTitle>Invitation unavailable</AlertTitle>
        <AlertDescription>This invitation is invalid, expired, or already used.</AlertDescription>
      </Alert>
    </main>
  )
}

export function AcceptInvitationPage() {
  const { token = "" } = useParams()
  const navigate = useNavigate()
  const preview = usePreviewInvitation(token, { query: { retry: false, enabled: Boolean(token) } })
  const accept = useAcceptInvitation({
    mutation: {
      onSuccess: async () => {
        clearSessionState()
        queryClient.removeQueries({ queryKey: ["/v1/auth/csrf"] })
        await queryClient.invalidateQueries({ queryKey: ["/v1/auth/session"] })
        window.history.replaceState({}, "", "/")
        navigate("/", { replace: true })
      },
    },
  })
  const form = useForm<InvitationValues>({
    resolver: zodResolver(invitationSchema),
    defaultValues: { email: "", display_name: "", password: "" },
  })
  const invitation = preview.data?.data

  useEffect(() => {
    if (invitation && "email" in invitation) {
      form.reset({ email: invitation.email, display_name: "", password: "" })
    }
  }, [form, invitation])

  if (preview.isPending) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">Loading invitation…</div>
    )
  }

  if (preview.isError || !invitation || !("workspace" in invitation)) {
    return <InvitationUnavailable />
  }

  return <InvitationCard invitation={invitation} form={form} accept={accept} token={token} />
}
