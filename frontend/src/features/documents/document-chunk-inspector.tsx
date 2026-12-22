import { useEffect, useRef, useState } from "react"

import { useGetDocumentChunk, useListDocumentChunks, type Chunk } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ChunkList } from "@/components/rag/chunk-list"
import { ChunkProvenance } from "@/components/rag/chunk-provenance"

type DocumentChunkInspectorProps = {
  documentId: string
  open: boolean
}

function statusFor(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  if (!response || typeof response !== "object" || !("status" in response)) return undefined
  return Number(response.status)
}

function isChunk(value: unknown): value is Chunk {
  return (
    typeof value === "object" &&
    value !== null &&
    "id" in value &&
    typeof value.id === "string" &&
    "content" in value &&
    typeof value.content === "string"
  )
}

function chunksFromResponse(data: unknown): Chunk[] {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return data.items.filter(isChunk)
}

function chunkFromResponse(data: unknown): Chunk | undefined {
  if (!data || typeof data !== "object" || !("content" in data)) return undefined
  return isChunk(data) ? data : undefined
}

function ChunkQueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const status = statusFor(error)
  if (status === 401) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Session expired</AlertTitle>
        <AlertDescription>Sign in again to inspect document chunks.</AlertDescription>
      </Alert>
    )
  }
  if (status === 403) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chunk access restricted</AlertTitle>
        <AlertDescription>
          This content is hidden by its ACL and cannot be displayed.
        </AlertDescription>
      </Alert>
    )
  }
  if (status === 404) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chunk not found or no longer visible</AlertTitle>
        <AlertDescription>
          The chunk may be hidden by its ACL or was replaced during reindexing.
        </AlertDescription>
      </Alert>
    )
  }
  return (
    <Alert variant="destructive">
      <AlertTitle>Chunks unavailable</AlertTitle>
      <AlertDescription>
        <p>Chunk provenance could not be loaded.</p>
        <Button className="mt-3" variant="outline" onClick={onRetry}>
          Retry
        </Button>
      </AlertDescription>
    </Alert>
  )
}

function ChunkDetail({
  chunkId,
  query,
}: {
  chunkId: string | null
  query: {
    isPending: boolean
    isError: boolean
    error?: unknown
    data?: { data?: unknown }
    refetch: () => unknown
  }
}) {
  if (chunkId === null) {
    return (
      <p className="text-sm text-muted-foreground">
        Select a chunk to inspect its content and provenance.
      </p>
    )
  }
  if (query.isPending) return <Skeleton className="h-72 w-full" />
  if (query.isError)
    return <ChunkQueryError error={query.error} onRetry={() => void query.refetch()} />

  const chunk = chunkFromResponse(query.data?.data)
  if (!chunk) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chunk unavailable</AlertTitle>
        <AlertDescription>The chunk response did not contain inspectable content.</AlertDescription>
      </Alert>
    )
  }
  return <ChunkProvenance chunk={chunk} />
}

export function DocumentChunkInspector({ documentId, open }: DocumentChunkInspectorProps) {
  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(null)
  const [cursor, setCursor] = useState<string | undefined>()
  const [chunkItems, setChunkItems] = useState<Chunk[]>([])
  const loadedPage = useRef<string | undefined>(undefined)
  const chunks = useListDocumentChunks(
    documentId,
    { limit: 20, cursor },
    {
      query: { enabled: open && documentId.length > 0, retry: false },
    },
  )
  const chunkDetail = useGetDocumentChunk(documentId, selectedChunkId ?? "", {
    query: { enabled: open && selectedChunkId !== null, retry: false },
  })

  const page = chunks.data?.data
  const pageItems = chunksFromResponse(page)
  const nextCursor = page && "next_cursor" in page ? page.next_cursor : null
  const visibleChunkItems = cursor === undefined && chunkItems.length === 0 ? pageItems : chunkItems

  useEffect(() => {
    if (!page || loadedPage.current === cursor) return
    loadedPage.current = cursor
    setChunkItems((current) => {
      if (cursor === undefined) return pageItems
      const knownIds = new Set(current.map((chunk) => chunk.id))
      return [...current, ...pageItems.filter((chunk) => !knownIds.has(chunk.id))]
    })
  }, [cursor, page, pageItems])

  return (
    <section className="space-y-4" aria-labelledby="chunk-inspector-heading">
      <div>
        <h3 id="chunk-inspector-heading" className="text-sm font-medium">
          Chunk inspector
        </h3>
        <p className="mt-1 text-xs text-muted-foreground">
          Inspect ACL-visible content and the provenance used to create its embedding.
        </p>
      </div>
      {chunks.isPending && <Skeleton className="h-28 w-full" />}
      {chunks.isError && (
        <ChunkQueryError error={chunks.error} onRetry={() => void chunks.refetch()} />
      )}
      {!chunks.isPending && !chunks.isError && visibleChunkItems.length === 0 && (
        <Alert>
          <AlertTitle>No visible chunks</AlertTitle>
          <AlertDescription>
            No chunks are available. The document may still be processing or protected by ACL.
            <Button className="mt-3" variant="outline" onClick={() => void chunks.refetch()}>
              Refresh chunks
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {!chunks.isPending && !chunks.isError && visibleChunkItems.length > 0 && (
        <>
          <ChunkList
            chunks={visibleChunkItems}
            selectedChunkId={selectedChunkId}
            onSelectChunk={setSelectedChunkId}
          />
          {nextCursor && (
            <Button
              type="button"
              variant="outline"
              className="w-full"
              disabled={chunks.isFetching}
              onClick={() => setCursor(nextCursor)}
            >
              {chunks.isFetching ? "Loading more chunks..." : "Load more chunks"}
            </Button>
          )}
          <ChunkDetail chunkId={selectedChunkId} query={chunkDetail} />
        </>
      )}
    </section>
  )
}
