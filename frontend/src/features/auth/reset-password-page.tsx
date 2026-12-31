import { zodResolver } from "@hookform/resolvers/zod"
import { useEffect, useState } from "react"
import { useForm } from "react-hook-form"
import { useNavigate } from "react-router"
import { z } from "zod"

import { useConfirmPasswordReset } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { clearSessionState } from "@/lib/api-client"

const resetSchema = z
  .object({
    new_password: z.string().min(12, "Use at least 12 characters.").max(256),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  })

type ResetValues = z.infer<typeof resetSchema>

export function ResetPasswordPage() {
  const navigate = useNavigate()
  const [token, setToken] = useState<string | null>(() => window.location.hash.slice(1) || null)
  const confirm = useConfirmPasswordReset()
  const form = useForm<ResetValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: { new_password: "", confirm_password: "" },
  })

  useEffect(() => {
    window.history.replaceState(
      {},
      document.title,
      `${window.location.pathname}${window.location.search}`,
    )
  }, [])

  const onSubmit = (values: ResetValues) => {
    if (!token) return
    confirm.mutate(
      { data: { token, new_password: values.new_password } },
      {
        onSuccess: () => {
          form.reset()
          setToken(null)
          clearSessionState()
          navigate("/login", { replace: true })
        },
      },
    )
  }

  if (!token) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
        <Alert variant="destructive" className="max-w-md">
          <AlertTitle>Reset link unavailable</AlertTitle>
          <AlertDescription>
            Open the complete reset link again or contact a workspace manager.
          </AlertDescription>
        </Alert>
      </main>
    )
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <Card className="w-full max-w-md border-border/70 shadow-sm">
        <CardHeader>
          <p className="text-sm font-semibold tracking-tight text-primary">Talipot RAG</p>
          <CardTitle className="text-2xl tracking-tight">Set a new password</CardTitle>
          <CardDescription>This link does not sign you in automatically.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" noValidate onSubmit={form.handleSubmit(onSubmit)}>
            {confirm.isError && (
              <Alert variant="destructive">
                <AlertTitle>Reset link unavailable</AlertTitle>
                <AlertDescription>
                  This reset link is invalid, expired, or already used.
                </AlertDescription>
              </Alert>
            )}
            <div className="space-y-2">
              <Label htmlFor="reset-new-password">New password</Label>
              <Input
                id="reset-new-password"
                type="password"
                autoComplete="new-password"
                {...form.register("new_password")}
              />
              {form.formState.errors.new_password && (
                <p className="text-sm text-destructive">
                  {form.formState.errors.new_password.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="reset-confirm-password">Confirm new password</Label>
              <Input
                id="reset-confirm-password"
                type="password"
                autoComplete="new-password"
                {...form.register("confirm_password")}
              />
              {form.formState.errors.confirm_password && (
                <p className="text-sm text-destructive">
                  {form.formState.errors.confirm_password.message}
                </p>
              )}
            </div>
            <Button type="submit" disabled={confirm.isPending}>
              {confirm.isPending ? "Saving…" : "Set new password"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  )
}
