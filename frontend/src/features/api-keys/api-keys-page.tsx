import { useState } from "react"

import {
  useGetSession,
  useListAclLabels,
  useListApiKeys,
  useRevokeApiKey,
  type ApiKey,
  type Role,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiKeyCreateDialog } from "@/features/api-keys/api-key-create-dialog"
import { OperationalStatus } from "@/components/rag/operational-status"
import { queryClient } from "@/lib/query-client"

function canManage(role: Role | undefined): boolean {
  return role === "owner" || role === "admin"
}

function formatExpiry(key: ApiKey): string {
  if (key.revoked_at) return "Revoked"
  if (key.expires_at) return new Date(key.expires_at).toLocaleDateString()
  return "Never"
}

function ApiKeyTable({ keys, onRevoke }: { keys: ApiKey[]; onRevoke: (key: ApiKey) => void }) {
  return (
    <div className="overflow-hidden rounded-xl border border-border/70 bg-card">
      <table className="w-full text-sm">
        <thead className="border-b border-border/70 bg-muted/30 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-4 py-3 font-medium">Name</th>
            <th className="px-4 py-3 font-medium">Prefix</th>
            <th className="px-4 py-3 font-medium">Scopes</th>
            <th className="px-4 py-3 font-medium">Expiry</th>
            <th className="px-4 py-3 text-right font-medium">Action</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/70">
          {keys.map((key) => (
            <tr key={key.id}>
              <td className="px-4 py-3 font-medium">{key.name}</td>
              <td className="px-4 py-3 font-mono text-xs">tlpt_{key.prefix}_…</td>
              <td className="px-4 py-3">
                <div className="flex flex-wrap gap-1">
                  {key.scopes.map((scope) => (
                    <Badge key={scope} variant="secondary" className="font-mono text-[11px]">
                      {scope}
                    </Badge>
                  ))}
                </div>
              </td>
              <td className="px-4 py-3 text-muted-foreground">{formatExpiry(key)}</td>
              <td className="px-4 py-3 text-right">
                {!key.revoked_at && (
                  <Button variant="outline" size="sm" onClick={() => onRevoke(key)}>
                    Revoke
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ApiKeysPage() {
  const session = useGetSession()
  const labels = useListAclLabels()
  const keys = useListApiKeys()
  const revoke = useRevokeApiKey()
  const [selected, setSelected] = useState<ApiKey | null>(null)
  const role =
    session.data?.data && "role" in session.data.data ? session.data.data.role : undefined
  const aclLabels = labels.data?.data && "items" in labels.data.data ? labels.data.data.items : []

  if (session.isPending || labels.isPending || keys.isPending) {
    return (
      <main className="space-y-6 p-6">
        <Skeleton className="h-12 w-64" />
        <Skeleton className="h-64 w-full" />
      </main>
    )
  }
  if (session.isError || labels.isError || keys.isError) {
    const forbidden = keys.error?.response?.status === 403
    return (
      <main className="p-6">
        <Alert variant="destructive">
          <AlertTitle>
            {forbidden ? "API key access restricted" : "API keys unavailable"}
          </AlertTitle>
          <AlertDescription>
            {forbidden
              ? "Only workspace owners and admins can manage API keys."
              : "Try again later."}
          </AlertDescription>
        </Alert>
      </main>
    )
  }
  if (!canManage(role)) {
    return (
      <main className="p-6">
        <Alert variant="destructive">
          <AlertTitle>API key access restricted</AlertTitle>
          <AlertDescription>Only workspace owners and admins can manage API keys.</AlertDescription>
        </Alert>
      </main>
    )
  }

  const items = keys.data?.data && "items" in keys.data.data ? keys.data.data.items : []
  const revokeSelected = () => {
    if (!selected) return
    revoke.mutate(
      { keyId: selected.id },
      {
        onSuccess: async () => {
          setSelected(null)
          await queryClient.invalidateQueries({ queryKey: ["/v1/api-keys"] })
        },
      },
    )
  }

  return (
    <main className="space-y-6 p-6">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm text-muted-foreground">External integrations</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">API Keys</h1>
          <p className="mt-2 max-w-xl text-sm text-muted-foreground">
            Tenant-bound credentials with explicit scopes and ACL labels.
          </p>
        </div>
        <OperationalStatus />
        <ApiKeyCreateDialog
          labels={aclLabels.map((label) => label.name)}
          onCreated={() => void queryClient.invalidateQueries({ queryKey: ["/v1/api-keys"] })}
        />
      </header>
      {items.length === 0 ? (
        <section className="rounded-xl border border-dashed border-border bg-card p-10 text-center">
          <h2 className="font-medium">No API keys yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Create a least-privilege key for your first integration.
          </p>
        </section>
      ) : (
        <ApiKeyTable keys={items} onRevoke={setSelected} />
      )}
      <Dialog open={selected !== null} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Revoke {selected?.name}?</DialogTitle>
            <DialogDescription>
              This immediately invalidates every REST and MCP request using this key.
            </DialogDescription>
          </DialogHeader>
          {revoke.isError && <p className="text-sm text-destructive">Unable to revoke this key.</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setSelected(null)}>
              Cancel
            </Button>
            <Button variant="destructive" disabled={revoke.isPending} onClick={revokeSelected}>
              {revoke.isPending ? "Revoking…" : "Revoke key"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  )
}
