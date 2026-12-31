import { useState } from "react"

import {
  useGetWorkspaceSettings,
  useGetSession,
  useUpdateWorkspaceSettings,
  type WorkspaceSettings,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button, buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { queryClient } from "@/lib/query-client"

function statusOf(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function getSettings(value: unknown): WorkspaceSettings | undefined {
  return value && typeof value === "object" && "deployment" in value
    ? (value as WorkspaceSettings)
    : undefined
}

function settingsErrorTitle(status: number | undefined): string {
  if (status === 401) return "Session expired"
  if (status === 403) return "Settings access restricted"
  return "Settings unavailable"
}

function settingsErrorDescription(status: number | undefined): string {
  return status === 401 ? "Sign in again to continue." : "We could not load workspace settings."
}

function updateErrorTitle(status: number | undefined): string {
  if (status === 401) return "Session expired"
  if (status === 403) return "Update not permitted"
  return "Update failed"
}

function updateErrorDescription(status: number | undefined): string {
  if (status === 401) return "Sign in again to continue."
  if (status === 403) return "A valid console session, role, and CSRF token are required."
  return "The workspace name was not changed."
}

export function SettingsPage() {
  const settings = useGetWorkspaceSettings({ query: { retry: false } })
  const session = useGetSession({ query: { retry: false } })
  const update = useUpdateWorkspaceSettings()
  const [name, setName] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const payload = getSettings(settings.data?.data)
  const role =
    session.data?.data && "role" in session.data.data ? session.data.data.role : undefined
  const canEdit = role === "owner" || role === "admin"

  if (settings.isPending || session.isPending)
    return (
      <main className="space-y-6 p-6 lg:p-8">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-80 w-full" />
      </main>
    )
  if (settings.isError || session.isError)
    return (
      <main className="p-6 lg:p-8">
        <Alert variant="destructive">
          <AlertTitle>
            {settingsErrorTitle(statusOf(settings.error) ?? statusOf(session.error))}
          </AlertTitle>
          <AlertDescription>
            {settingsErrorDescription(statusOf(settings.error) ?? statusOf(session.error))}
          </AlertDescription>
        </Alert>
      </main>
    )
  if (!payload) return null

  const currentName = name ?? payload.name
  const onSubmit = () => {
    const normalized = currentName.trim()
    if (!normalized || normalized.length > 200) {
      setValidationError("Workspace name must be between 1 and 200 characters.")
      return
    }
    setValidationError(null)
    update.mutate(
      { data: { name: normalized } },
      {
        onSuccess: () => {
          void queryClient.invalidateQueries({ queryKey: ["/v1/workspace/settings"] })
        },
      },
    )
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header>
        <p className="text-sm text-muted-foreground">Workspace administration</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Metadata is editable by owners and admins. Deployment configuration is read-only.
        </p>
      </header>
      {update.isSuccess && (
        <Alert>
          <AlertTitle>Settings updated</AlertTitle>
          <AlertDescription>The workspace metadata has been saved.</AlertDescription>
        </Alert>
      )}
      {update.isError && (
        <Alert variant="destructive">
          <AlertTitle>{updateErrorTitle(statusOf(update.error))}</AlertTitle>
          <AlertDescription>{updateErrorDescription(statusOf(update.error))}</AlertDescription>
        </Alert>
      )}
      <Card>
        <CardHeader>
          <CardTitle>Workspace metadata</CardTitle>
          <CardDescription>Safe tenant information used across the console.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="workspace-name">Workspace name</Label>
            <Input
              id="workspace-name"
              value={currentName}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">The slug cannot be changed here.</p>
            {validationError && <p className="text-sm text-destructive">{validationError}</p>}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="workspace-slug">Workspace slug</Label>
              <Input id="workspace-slug" value={payload.slug} readOnly />
            </div>
            <div className="space-y-2">
              <Label>Workspace ID</Label>
              <Input value={payload.id} readOnly className="font-mono text-xs" />
            </div>
          </div>
          {canEdit ? (
            <Button onClick={onSubmit} disabled={update.isPending} aria-busy={update.isPending}>
              {update.isPending ? "Saving..." : "Save changes"}
            </Button>
          ) : (
            <p className="text-sm text-muted-foreground">
              Only workspace owners and admins can edit workspace metadata.
            </p>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Account security</CardTitle>
          <CardDescription>Update your password and revoke active sessions.</CardDescription>
        </CardHeader>
        <CardContent>
          <a className={buttonVariants({ variant: "outline" })} href="/settings/security">
            Open security settings
          </a>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Deployment configuration</CardTitle>
          <CardDescription>
            These values are intentionally read-only and exclude secrets and paths.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          {Object.entries(payload.deployment).map(([key, value]) => (
            <div key={key} className="space-y-1">
              <p className="text-xs text-muted-foreground">{key.replaceAll("_", " ")}</p>
              <p className="font-mono text-sm">{String(value)}</p>
            </div>
          ))}
        </CardContent>
      </Card>
    </main>
  )
}
