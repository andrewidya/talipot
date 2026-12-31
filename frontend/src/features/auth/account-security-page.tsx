import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { useNavigate } from "react-router"
import { z } from "zod"

import { useChangePassword } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { clearSessionState } from "@/lib/api-client"

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z.string().min(12, "Use at least 12 characters.").max(256),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  })

type PasswordValues = z.infer<typeof passwordSchema>

function errorStatus(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function passwordErrorMessage(status: number | undefined): string {
  if (status === 401) return "Your session expired. Sign in again."
  if (status === 403) return "The current password or security proof was rejected."
  if (status === 422) return "Choose a different replacement password."
  return "The password could not be changed. Try again."
}

export function AccountSecurityPage() {
  const navigate = useNavigate()
  const changePassword = useChangePassword()
  const form = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: "", new_password: "", confirm_password: "" },
  })

  const onSubmit = (values: PasswordValues) => {
    changePassword.mutate(
      {
        data: {
          current_password: values.current_password,
          new_password: values.new_password,
        },
      },
      {
        onSuccess: () => {
          form.reset()
          clearSessionState()
          navigate("/login", { replace: true })
        },
      },
    )
  }

  const status = errorStatus(changePassword.error)
  const errorMessage = passwordErrorMessage(status)

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header>
        <p className="text-sm text-muted-foreground">Account</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Security</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Changing your password signs out every active session.
        </p>
      </header>
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>Change password</CardTitle>
          <CardDescription>Use your current password to choose a new one.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" noValidate onSubmit={form.handleSubmit(onSubmit)}>
            {changePassword.isError && (
              <Alert variant="destructive">
                <AlertTitle>Unable to change password</AlertTitle>
                <AlertDescription>{errorMessage}</AlertDescription>
              </Alert>
            )}
            <div className="space-y-2">
              <Label htmlFor="current-password">Current password</Label>
              <Input
                id="current-password"
                type="password"
                autoComplete="current-password"
                {...form.register("current_password")}
              />
              {form.formState.errors.current_password && (
                <p className="text-sm text-destructive">
                  {form.formState.errors.current_password.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="new-password">New password</Label>
              <Input
                id="new-password"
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
              <Label htmlFor="confirm-password">Confirm new password</Label>
              <Input
                id="confirm-password"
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
            <Button type="submit" disabled={changePassword.isPending}>
              {changePassword.isPending ? "Changing…" : "Change password"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  )
}
