import type { Chunk } from "@/api/generated"

type ChunkProvenanceProps = {
  chunk: Chunk
}

function pageRange(chunk: Chunk): string {
  if (chunk.page_start === null || chunk.page_start === undefined) return "Unavailable"
  if (
    chunk.page_end === null ||
    chunk.page_end === undefined ||
    chunk.page_end === chunk.page_start
  ) {
    return `${chunk.page_start}`
  }
  return `${chunk.page_start}-${chunk.page_end}`
}

function MetadataField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words font-mono text-xs">{value}</dd>
    </div>
  )
}

export function ChunkProvenance({ chunk }: ChunkProvenanceProps) {
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border/70 bg-muted/30 p-4">
        <div className="mb-2 flex items-center justify-between gap-3">
          <h4 className="text-sm font-medium">Chunk content</h4>
          <span className="font-mono text-xs text-muted-foreground">#{chunk.chunk_index + 1}</span>
        </div>
        <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-6">
          {chunk.content}
        </pre>
      </div>

      <dl className="grid gap-4 rounded-xl border border-border/70 p-4 sm:grid-cols-2">
        <MetadataField label="Page range" value={pageRange(chunk)} />
        <MetadataField
          label="Heading path"
          value={chunk.heading_path?.join(" / ") || "Document root"}
        />
        <MetadataField label="Content tokens" value={String(chunk.content_token_count)} />
        <MetadataField label="Embedding tokens" value={String(chunk.embedding_token_count)} />
        <MetadataField label="Parser version" value={chunk.parser_version} />
        <MetadataField label="Chunker version" value={chunk.chunker_version} />
        <MetadataField label="Block types" value={chunk.block_types.join(", ")} />
        <MetadataField label="ACL labels" value={chunk.allowed_roles.join(", ")} />
        <MetadataField
          label="Source offsets"
          value={`${chunk.source_start ?? "?"}-${chunk.source_end ?? "?"}`}
        />
        <MetadataField label="Content hash" value={chunk.content_hash} />
      </dl>

      <div>
        <h4 className="text-sm font-medium">Embedding provenance</h4>
        <dl className="mt-2 grid gap-4 rounded-xl border border-border/70 p-4 sm:grid-cols-2">
          <MetadataField label="Model" value={chunk.embedding.model} />
          <MetadataField label="Revision" value={chunk.embedding.revision} />
          <MetadataField label="Dimension" value={String(chunk.embedding.dimension)} />
          <MetadataField label="Prefix" value={chunk.embedding.prefix} />
          <MetadataField label="Input tokens" value={String(chunk.embedding.token_count)} />
          <MetadataField label="Input hash" value={chunk.embedding.input_hash} />
        </dl>
      </div>
    </div>
  )
}
