import { RefreshCw, ShieldCheck } from "lucide-react"
import { useState } from "react"

import {
  useListAuditEvents,
  type AuditEventList,
  type ListAuditEventsParams,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"

function statusOf(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function safeMetadata(metadata: Record<string, unknown> | undefined): string {
  if (!metadata) return "-"
  return Object.entries(metadata)
    .slice(0, 12)
    .map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(" · ")
}

function getAuditList(value: unknown): AuditEventList | undefined {
  return value && typeof value === "object" && "items" in value
    ? (value as AuditEventList)
    : undefined
}

function auditErrorMessage(isExpired: boolean, isForbidden: boolean): string {
  if (isExpired) return "Your session expired. Sign in again to continue."
  if (isForbidden) return "Only workspace owners and admins can view audit events."
  return "We could not load the audit log. Try again."
}

export function AuditPage() {
  const [filters, setFilters] = useState({ actor: "", action: "", result: "" })
  const [cursor, setCursor] = useState<string | undefined>()
  const params: ListAuditEventsParams = {
    actor: filters.actor || undefined,
    action: filters.action || undefined,
    result: filters.result || undefined,
    cursor,
    limit: 25,
  }
  const audit = useListAuditEvents(params, { query: { retry: false } })
  const payload = getAuditList(audit.data?.data)
  const events = payload?.items ?? []
  const isForbidden = statusOf(audit.error) === 403
  const isExpired = statusOf(audit.error) === 401
  const hasFilters = Object.values(filters).some(Boolean)

  if (audit.isPending) {
    return (
      <main className="space-y-6 p-6 lg:p-8">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-96 w-full" />
      </main>
    )
  }

  if (audit.isError) {
    return (
      <main className="p-6 lg:p-8">
        <Alert variant="destructive">
          <AlertTitle>
            {isForbidden ? "Audit access restricted" : "Audit log unavailable"}
          </AlertTitle>
          <AlertDescription>{auditErrorMessage(isExpired, isForbidden)}</AlertDescription>
        </Alert>
      </main>
    )
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm text-muted-foreground">Workspace security</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Audit log</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Tenant-scoped administrative and retrieval activity.
          </p>
        </div>
        <Button variant="outline" onClick={() => void audit.refetch()} disabled={audit.isFetching}>
          <RefreshCw className={audit.isFetching ? "size-4 animate-spin" : "size-4"} />
          Refresh
        </Button>
      </header>
      <Card>
        <CardContent className="grid gap-3 pt-6 md:grid-cols-3">
          <Input
            aria-label="Filter actor"
            placeholder="Actor ID"
            value={filters.actor}
            onChange={(event) => {
              setFilters((current) => ({ ...current, actor: event.target.value }))
              setCursor(undefined)
            }}
          />
          <Input
            aria-label="Filter action"
            placeholder="Action"
            value={filters.action}
            onChange={(event) => {
              setFilters((current) => ({ ...current, action: event.target.value }))
              setCursor(undefined)
            }}
          />
          <Input
            aria-label="Filter result"
            placeholder="Result"
            value={filters.result}
            onChange={(event) => {
              setFilters((current) => ({ ...current, result: event.target.value }))
              setCursor(undefined)
            }}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="size-4" />
            Events
          </CardTitle>
        </CardHeader>
        <CardContent>
          {events.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              {hasFilters
                ? "No audit events match the current filters."
                : "No audit events have been recorded yet."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="border-b text-xs uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="pb-3 pr-4">Time</th>
                    <th className="pb-3 pr-4">Action</th>
                    <th className="pb-3 pr-4">Actor</th>
                    <th className="pb-3 pr-4">Result</th>
                    <th className="pb-3">Metadata</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {events.map((event) => (
                    <tr key={event.id}>
                      <td className="py-3 pr-4 font-mono text-xs text-muted-foreground">
                        {new Date(event.created_at).toLocaleString()}
                      </td>
                      <td className="py-3 pr-4 font-medium">{event.action}</td>
                      <td className="py-3 pr-4 font-mono text-xs">{event.actor_id}</td>
                      <td className="py-3 pr-4">
                        <Badge variant={event.result === "ok" ? "secondary" : "destructive"}>
                          {event.result}
                        </Badge>
                      </td>
                      <td className="max-w-md py-3 text-xs text-muted-foreground">
                        {safeMetadata(event.metadata)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {payload?.next_cursor && (
            <div className="mt-5 flex justify-end">
              <Button variant="outline" onClick={() => setCursor(payload.next_cursor ?? undefined)}>
                Next page
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  )
}
