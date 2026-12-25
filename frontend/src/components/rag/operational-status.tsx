import { Clock3 } from "lucide-react"

import { useGetObservabilitySummary } from "@/api/generated"
import { Badge } from "@/components/ui/badge"

export function OperationalStatus() {
  const summary = useGetObservabilitySummary(
    { window: "24h" },
    { query: { retry: false, staleTime: 30_000 } },
  )
  const payload = summary.data?.data
  const generatedAt =
    payload && typeof payload === "object" && "generated_at" in payload
      ? String(payload.generated_at)
      : undefined

  if (summary.isPending) return <Badge variant="outline">Checking status</Badge>
  if (summary.isError || !generatedAt) return <Badge variant="outline">Status unavailable</Badge>
  return (
    <Badge variant="outline" className="gap-1 font-mono text-[10px]">
      <Clock3 className="size-3" /> Updated {new Date(generatedAt).toLocaleTimeString()}
    </Badge>
  )
}
