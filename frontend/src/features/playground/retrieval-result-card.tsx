import { FileText, Hash, Layers3, ShieldCheck } from "lucide-react"

import type { SearchResult } from "@/api/generated"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

type RetrievalResultCardProps = {
  result: SearchResult
}

function scoreClass(score: number): string {
  if (score >= 0.75) return "text-teal-600 dark:text-teal-400"
  if (score >= 0.5) return "text-amber-600 dark:text-amber-400"
  return "text-muted-foreground"
}

function pageLabel(result: SearchResult): string {
  if (result.page_start === null) return `Chunk ${result.chunk_index}`
  if (result.page_start === result.page_end)
    return `Page ${result.page_start} · Chunk ${result.chunk_index}`
  return `Pages ${result.page_start}-${result.page_end} · Chunk ${result.chunk_index}`
}

function Score({ label, value }: { label: string; value: number | null }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="font-mono text-xs">{value === null ? "--" : value.toFixed(3)}</div>
    </div>
  )
}

export function RetrievalResultCard({ result }: RetrievalResultCardProps) {
  return (
    <Card className="border-border/70 bg-card/95">
      <CardHeader className="gap-3 border-b border-border/60 pb-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="gap-1 font-mono text-[10px]">
                <FileText /> {pageLabel(result)}
              </Badge>
              {result.allowed_roles.map((role) => (
                <Badge key={role} variant="secondary" className="gap-1 text-[10px]">
                  <ShieldCheck /> {role}
                </Badge>
              ))}
            </div>
            <CardTitle className="mt-3 truncate text-base">{result.document_title}</CardTitle>
          </div>
          <div className="shrink-0 text-right">
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">
              Relevance
            </div>
            <div className={`font-mono text-xl font-semibold ${scoreClass(result.final_score)}`}>
              {result.final_score.toFixed(3)}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <Layers3 className="size-3" /> {result.collection_id}
          </span>
          <span className="inline-flex items-center gap-1">
            <Hash className="size-3" /> {result.citation}
          </span>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <p className="whitespace-pre-wrap text-sm leading-7 text-foreground">{result.content}</p>
        <div className="grid grid-cols-2 gap-3 border-t border-border/60 pt-3 sm:grid-cols-4">
          <Score label="RRF" value={result.rrf_score} />
          <Score label="Vector" value={result.vector_score} />
          <Score label="Keyword" value={result.keyword_score} />
          <Score label="Rerank" value={result.rerank_score} />
        </div>
      </CardContent>
    </Card>
  )
}
