import { RefreshCw } from "lucide-react"
import {
  useListAuditEvents,
  type AuditEventList,
  type ListAuditEventsParams,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { AuditEventTable } from "./audit-event-table"
import { AuditFilterBar } from "./audit-filter-bar"
import type { AuditFilters } from "./audit-filter-types"
import { useAuditFilters } from "./use-audit-filters"

function statusOf(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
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

function optionalFilter(value: string): string | undefined {
  return value || undefined
}

function hasActiveFilters(filters: AuditFilters): boolean {
  return Object.values(filters).some(Boolean)
}

function auditErrorTitle(isForbidden: boolean): string {
  return isForbidden ? "Audit access restricted" : "Audit log unavailable"
}

function refreshIconClass(isFetching: boolean): string {
  return isFetching ? "size-4 animate-spin" : "size-4"
}

export function AuditPage() {
  const {
    filters,
    actionSearch,
    cursor,
    handleActorChange,
    handleActionChange,
    handleActionInputChange,
    handleResultChange,
    setNextCursor,
  } = useAuditFilters()
  const params: ListAuditEventsParams = {
    actor: optionalFilter(filters.actor),
    action: optionalFilter(filters.action),
    result: optionalFilter(filters.result),
    cursor,
    limit: 25,
  }
  const audit = useListAuditEvents(params, { query: { retry: false } })
  const payload = getAuditList(audit.data?.data)
  const events = payload?.items ?? []
  const isForbidden = statusOf(audit.error) === 403
  const isExpired = statusOf(audit.error) === 401
  const hasFilters = hasActiveFilters(filters)

  function handleNextPage(): void {
    setNextCursor(payload?.next_cursor)
  }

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
          <AlertTitle>{auditErrorTitle(isForbidden)}</AlertTitle>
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
          <RefreshCw className={refreshIconClass(audit.isFetching)} />
          Refresh
        </Button>
      </header>
      <AuditFilterBar
        filters={filters}
        actionSearch={actionSearch}
        onActorChange={handleActorChange}
        onActionChange={handleActionChange}
        onActionInputChange={handleActionInputChange}
        onResultChange={handleResultChange}
      />
      <AuditEventTable
        events={events}
        hasFilters={hasFilters}
        nextCursor={payload?.next_cursor}
        onNextPage={handleNextPage}
      />
    </main>
  )
}
