import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { useLocation, useNavigate } from "react-router"
import { z } from "zod"

import { useLogin } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { clearSessionState } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
})

type LoginValues = z.infer<typeof loginSchema>

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === "object"
    ? (value as Record<string, unknown>)
    : undefined
}

function getErrorCode(error: unknown): string | undefined {
  const errorRecord = asRecord(error)
  const response = asRecord(errorRecord?.response)
  const data = asRecord(response?.data)
  const apiError = asRecord(data?.error)
  return apiError && "code" in apiError ? String(apiError.code) : undefined
}

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const login = useLogin({
    mutation: {
      onSuccess: async () => {
        clearSessionState()
        queryClient.removeQueries({ queryKey: ["/v1/auth/csrf"] })
        await queryClient.invalidateQueries({ queryKey: ["/v1/auth/session"] })
        const from = typeof location.state?.from === "string" ? location.state.from : "/"
        navigate(from, { replace: true })
      },
    },
  })
  const form = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  })
  const errorCode = getErrorCode(login.error)

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <Card className="w-full max-w-md border-border/70 shadow-sm">
        <CardHeader className="space-y-2">
          <p className="text-sm font-semibold tracking-tight text-primary">Talipot RAG</p>
          <CardTitle className="text-2xl tracking-tight">Sign in</CardTitle>
          <CardDescription>Use your workspace account to manage retrieval.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-5"
            onSubmit={form.handleSubmit((values) => login.mutate({ data: values }))}
            noValidate
          >
            {login.isError && (
              <Alert variant="destructive" role="alert">
                <AlertTitle>
                  {errorCode === "rate_limited" ? "Too many attempts" : "Unable to sign in"}
                </AlertTitle>
                <AlertDescription>
                  {errorCode === "rate_limited"
                    ? "Wait a moment before trying again."
                    : "The email or password is incorrect."}
                </AlertDescription>
              </Alert>
            )}
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" {...form.register("email")} />
              {form.formState.errors.email && (
                <p className="text-sm text-destructive">{form.formState.errors.email.message}</p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                {...form.register("password")}
              />
              {form.formState.errors.password && (
                <p className="text-sm text-destructive">{form.formState.errors.password.message}</p>
              )}
            </div>
            <Button className="w-full" type="submit" disabled={login.isPending}>
              {login.isPending ? "Signing in…" : "Sign in"}
            </Button>
            <p className="text-center text-sm text-muted-foreground">
              Need a reset link? Contact your workspace owner or admin.
            </p>
          </form>
        </CardContent>
      </Card>
    </main>
  )
}
