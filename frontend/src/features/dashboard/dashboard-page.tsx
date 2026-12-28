import {
  Activity,
  AlertTriangle,
  Clock3,
  Database,
  FileText,
  Gauge,
  UsersRound,
} from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"

import {
  ObservabilityWindow,
  useGetObservabilitySummary,
  useGetSession,
  type OperationalSnapshot,
  type OperationalSummary,
  type Role,
  type WorkerStatus,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

const windows: ObservabilityWindow[] = ["1h", "24h", "7d", "30d"]

function errorStatus(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function getSummary(value: unknown): OperationalSummary | undefined {
  return value && typeof value === "object" && "snapshot" in value && "activity" in value
    ? (value as OperationalSummary)
    : undefined
}

function formatAge(timestamp: string | null | undefined): string {
  if (!timestamp) return "-"
  const elapsed = Math.max(0, (Date.now() - new Date(timestamp).getTime()) / 1000)
  if (!Number.isFinite(elapsed)) return "-"
  if (elapsed < 60) return `${Math.round(elapsed)}s`
  if (elapsed < 3600) return `${Math.round(elapsed / 60)}m`
  return `${Math.round(elapsed / 3600)}h`
}

function MetricCard({
  label,
  value,
  icon: Icon,
}: {
  label: string
  value: number | undefined
  icon: typeof Database
}) {
  return (
    <Card size="sm">
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <CardDescription>{label}</CardDescription>
        <Icon className="size-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <p className="font-mono text-2xl font-semibold">{value ?? "-"}</p>
      </CardContent>
    </Card>
  )
}

function SnapshotCards({
  snapshot,
  isManager,
}: {
  snapshot: OperationalSnapshot
  isManager: boolean
}) {
  return (
    <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Workspace metrics">
      <MetricCard
        label="Collections"
        value={snapshot.collections_count ?? undefined}
        icon={Database}
      />
      <MetricCard label="Documents" value={snapshot.documents_count ?? undefined} icon={FileText} />
      {isManager && (
        <MetricCard label="Members" value={snapshot.members_count ?? undefined} icon={UsersRound} />
      )}
      {isManager && (
        <MetricCard label="Chunks" value={snapshot.chunks_count ?? undefined} icon={Gauge} />
      )}
    </section>
  )
}

function IngestionCard({
  counts,
  ingestion,
  isManager,
}: {
  counts: OperationalSnapshot["documents_by_status"]
  ingestion: OperationalSummary["ingestion"]
  isManager: boolean
}) {
  const visibleCounts = isManager
    ? {
        queued: ingestion.queued_count,
        processing: ingestion.processing_count,
        ready: ingestion.ready_count,
        failed: ingestion.failed_count,
      }
    : counts
  return (
    <Card>
      <CardHeader>
        <CardTitle>Ingestion status</CardTitle>
        <CardDescription>Current document pipeline state.</CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {(["queued", "processing", "ready", "failed"] as const).map((status) => (
          <div key={status} className="rounded-lg border border-border/70 p-3">
            <p className="text-muted-foreground capitalize">{status}</p>
            <p className="mt-1 font-mono text-lg font-semibold">{visibleCounts?.[status] ?? 0}</p>
          </div>
        ))}
      </CardContent>
      {isManager && ingestion.available && (
        <CardContent className="grid grid-cols-2 gap-3 border-t text-sm sm:grid-cols-5">
          <div>
            <p className="text-muted-foreground">Retrying</p>
            <p className="font-mono">{ingestion.retrying_count ?? 0}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Oldest queued</p>
            <p className="font-mono">
              {ingestion.oldest_queued_age_seconds == null
                ? "-"
                : `${Math.round(ingestion.oldest_queued_age_seconds)}s`}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Cleanup pending</p>
            <p className="font-mono">{ingestion.cleanup_pending_count ?? 0}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Cleanup failed</p>
            <p className="font-mono">{ingestion.cleanup_failed_count ?? 0}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Oldest cleanup</p>
            <p className="font-mono">{formatAge(ingestion.oldest_cleanup_at)}</p>
          </div>
        </CardContent>
      )}
    </Card>
  )
}

function DashboardLoading() {
  return (
    <main className="space-y-6 p-6 lg:p-8">
      <Skeleton className="h-32 w-full" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-28" />
        ))}
      </div>
      <Skeleton className="h-48 w-full" />
    </main>
  )
}

function DashboardError({ forbidden }: { forbidden: boolean }) {
  return (
    <main className="p-6 lg:p-8">
      <Alert variant="destructive">
        <AlertTriangle className="size-4" />
        <AlertTitle>
          {forbidden ? "Dashboard access restricted" : "Dashboard unavailable"}
        </AlertTitle>
        <AlertDescription>
          {forbidden
            ? "Your role cannot access operational metrics."
            : "Operational metrics could not be loaded. Try again."}
        </AlertDescription>
      </Alert>
    </main>
  )
}

function WorkerStatusRow({ worker }: { worker: WorkerStatus }) {
  const roleLabel = worker.role === "document_cleanup" ? "Document cleanup" : "Ingestion"
  return (
    <div className="rounded-lg border border-border/70 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-medium">{roleLabel}</p>
          <p className="font-mono text-xs text-muted-foreground">{worker.worker_id}</p>
        </div>
        <Badge variant={worker.stale ? "destructive" : "secondary"}>
          {worker.stale ? "stale" : worker.status}
        </Badge>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>Capacity: {worker.capacity}</span>
        <span>Restarts: {worker.restart_count}</span>
        {worker.last_failure_code && <span>Last failure: {worker.last_failure_code}</span>}
      </div>
    </div>
  )
}

export function DashboardPage() {
  const [window, setWindow] = useState<ObservabilityWindow>("24h")
  const session = useGetSession()
  const summary = useGetObservabilitySummary({ window }, { query: { retry: false } })
  const sessionPayload = session.data?.data
  const role =
    sessionPayload && typeof sessionPayload === "object" && "role" in sessionPayload
      ? (sessionPayload.role as Role)
      : undefined
  const payload = getSummary(summary.data?.data)

  if (summary.isPending || session.isPending) return <DashboardLoading />
  if (summary.isError) return <DashboardError forbidden={errorStatus(summary.error) === 403} />
  if (!payload) return <DashboardError forbidden={false} />

  const isManager = role === "owner" || role === "admin"
  const snapshot = payload.snapshot

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <section className="relative overflow-hidden rounded-2xl border border-border/70 bg-card p-6 ring-1 ring-foreground/5 lg:p-8">
        <div className="pointer-events-none absolute -right-20 -top-24 size-64 rounded-full bg-primary/10 blur-3xl" />
        <div className="relative flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div>
            <Badge variant="outline" className="font-mono text-[11px] uppercase tracking-wider">
              Operational overview
            </Badge>
            {payload.generated_at && (
              <p className="mt-3 flex items-center gap-1 text-xs text-muted-foreground">
                <Clock3 className="size-3" />
                Updated {new Date(payload.generated_at).toLocaleString()}
              </p>
            )}
            <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">
              Workspace health at a glance.
            </h1>
            <p className="mt-3 max-w-2xl text-base leading-7 text-muted-foreground">
              {isManager
                ? "Monitor ingestion, retrieval activity, and worker availability."
                : "Review the knowledge content visible to your role."}
            </p>
          </div>
          <div className="w-full md:w-32">
            <label className="text-xs text-muted-foreground" htmlFor="activity-window">
              Activity window
            </label>
            <Select
              value={window}
              onValueChange={(value) => setWindow(value as ObservabilityWindow)}
            >
              <SelectTrigger id="activity-window" className="mt-1">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {windows.map((value) => (
                  <SelectItem key={value} value={value}>
                    {value}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      </section>

      {!snapshot.available && (
        <Alert variant="destructive">
          <AlertTitle>Snapshot partially unavailable</AlertTitle>
          <AlertDescription>Some workspace counts are temporarily unavailable.</AlertDescription>
        </Alert>
      )}
      <SnapshotCards snapshot={snapshot} isManager={isManager} />
      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <IngestionCard
          counts={snapshot.documents_by_status}
          ingestion={payload.ingestion}
          isManager={isManager}
        />
        <Card>
          <CardHeader>
            <CardTitle>Activity</CardTitle>
            <CardDescription>{payload.window} window</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {payload.activity.available ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">REST searches</span>
                  <span className="font-mono">{payload.activity.search_count ?? 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Search failures</span>
                  <span className="font-mono">{payload.activity.search_failure_count ?? 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Average latency</span>
                  <span className="font-mono">
                    {payload.activity.average_latency_ms?.toFixed(0) ?? "-"} ms
                  </span>
                </div>
              </>
            ) : (
              <p className="text-muted-foreground">
                Activity metrics are restricted to workspace managers.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
      {!payload.ingestion.available && (
        <Alert variant="destructive">
          <AlertTitle>Ingestion metrics partially unavailable</AlertTitle>
          <AlertDescription>
            Queue health could not be read. Current document counts remain visible.
          </AlertDescription>
        </Alert>
      )}
      {isManager && !payload.activity.available && (
        <Alert variant="destructive">
          <AlertTitle>Activity metrics partially unavailable</AlertTitle>
          <AlertDescription>Search activity could not be read safely.</AlertDescription>
        </Alert>
      )}
      {isManager && payload.workers.available && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Activity className="size-4" />
              Worker liveness
            </CardTitle>
            <CardDescription>Persisted process heartbeats.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {(payload.workers.workers ?? []).map((worker) => (
              <WorkerStatusRow key={worker.worker_id} worker={worker} />
            ))}
            {(payload.workers.workers ?? []).length === 0 && (
              <p className="text-sm text-muted-foreground">No workers have reported a heartbeat.</p>
            )}
          </CardContent>
        </Card>
      )}
      {isManager && !payload.workers.available && (
        <Alert variant="destructive">
          <AlertTitle>Worker status partially unavailable</AlertTitle>
          <AlertDescription>Worker heartbeat data could not be read.</AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap gap-3">
        <Link to="/documents" className={cn(buttonVariants({ variant: "outline" }))}>
          View documents
        </Link>
        {isManager && (
          <Link to="/audit" className={cn(buttonVariants())}>
            Open audit log
          </Link>
        )}
        {isManager && (
          <Link to="/settings" className={cn(buttonVariants({ variant: "ghost" }))}>
            Workspace settings
          </Link>
        )}
      </div>
    </main>
  )
}
