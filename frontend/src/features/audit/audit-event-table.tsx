import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { ShieldCheck } from "lucide-react"
import type { AuditEvent } from "@/api/generated"

type AuditEventTableProps = {
  events: AuditEvent[]
  hasFilters: boolean
  nextCursor: string | null | undefined
  onNextPage: () => void
}

function safeMetadata(metadata: Record<string, unknown> | undefined): string {
  if (!metadata) return "-"
  return Object.entries(metadata)
    .slice(0, 12)
    .map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(" · ")
}

export function AuditEventTable({
  events,
  hasFilters,
  nextCursor,
  onNextPage,
}: AuditEventTableProps) {
  return (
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
        {nextCursor && (
          <div className="mt-5 flex justify-end">
            <Button variant="outline" onClick={onNextPage}>
              Next page
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
