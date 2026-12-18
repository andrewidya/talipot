import { AlertCircle, CheckCircle2, Clock3, Loader2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import type { DocumentStatus } from "@/api/generated"

const statusConfig: Record<
  DocumentStatus,
  { label: string; icon: typeof Clock3; className?: string }
> = {
  queued: { label: "Queued", icon: Clock3 },
  processing: { label: "Processing", icon: Loader2, className: "animate-spin" },
  ready: { label: "Ready", icon: CheckCircle2, className: "text-teal-600" },
  failed: { label: "Failed", icon: AlertCircle, className: "text-destructive" },
}

export function IngestionStatusBadge({ status }: { status: DocumentStatus }) {
  const config = statusConfig[status]
  const Icon = config.icon

  return (
    <Badge variant="outline" className="gap-1.5">
      <Icon className={`size-3.5 ${config.className ?? ""}`} aria-hidden="true" />
      <span>{config.label}</span>
    </Badge>
  )
}
