import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import type { Chunk } from "@/api/generated"

type ChunkListProps = {
  chunks: Chunk[]
  selectedChunkId: string | null
  onSelectChunk: (chunkId: string) => void
}

function pageLabel(chunk: Chunk): string {
  if (chunk.page_start === null || chunk.page_start === undefined) return "Page unavailable"
  if (
    chunk.page_end === null ||
    chunk.page_end === undefined ||
    chunk.page_end === chunk.page_start
  ) {
    return `Page ${chunk.page_start}`
  }
  return `Pages ${chunk.page_start}-${chunk.page_end}`
}

export function ChunkList({ chunks, selectedChunkId, onSelectChunk }: ChunkListProps) {
  return (
    <div className="grid gap-2" aria-label="Document chunks">
      {chunks.map((chunk) => (
        <Button
          key={chunk.id}
          type="button"
          variant={selectedChunkId === chunk.id ? "secondary" : "outline"}
          className="h-auto justify-between gap-3 px-3 py-2 text-left"
          aria-pressed={selectedChunkId === chunk.id}
          onClick={() => onSelectChunk(chunk.id)}
        >
          <span className="min-w-0">
            <span className="block font-mono text-xs">Chunk {chunk.chunk_index + 1}</span>
            <span className="mt-1 block truncate text-xs text-muted-foreground">
              {chunk.heading_path?.join(" / ") || "Document root"}
            </span>
          </span>
          <span className="flex shrink-0 items-center gap-2">
            <Badge variant="outline" className="font-mono text-[10px]">
              {pageLabel(chunk)}
            </Badge>
            <span className="font-mono text-[10px] text-muted-foreground">
              {chunk.content_token_count} tok
            </span>
          </span>
        </Button>
      ))}
    </div>
  )
}
