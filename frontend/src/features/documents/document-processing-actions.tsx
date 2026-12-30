import { Loader2, RotateCcw } from "lucide-react"

import {
  getGetDocumentQueryKey,
  useReindexDocument,
  useRetryDocument,
  type Document,
  type Role,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { clearSessionState } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"

type DocumentProcessingActionsProps = {
  document: Document
  role?: Role
}

function statusFor(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function canReprocess(role?: Role): boolean {
  return role === "owner" || role === "admin" || role === "editor"
}

function mutationErrorMessage(error: unknown): string {
  const status = statusFor(error)
  if (status === 401) return "Session expired. Sign in again to continue."
  if (status === 403) return "Your role cannot reprocess this document."
  if (status === 404) return "This document is no longer visible."
  if (status === 409) return "The document state changed. Refresh and try again."
  if (status === 422) return "This document cannot be reprocessed in its current state."
  return "Could not update document processing. Try again."
}

async function refreshDocumentQueries(documentId: string): Promise<void> {
  await queryClient.invalidateQueries({ queryKey: ["/v1/documents"] })
  await queryClient.invalidateQueries({ queryKey: getGetDocumentQueryKey(documentId) })
}

export function DocumentProcessingActions({ document, role }: DocumentProcessingActionsProps) {
  const retry = useRetryDocument()
  const reindex = useReindexDocument()
  const canAct = canReprocess(role)
  const canRetry = canAct && document.status === "failed"
  const canReindex = canAct && (document.status === "ready" || document.status === "failed")
  const isPending = retry.isPending || reindex.isPending
  const mutationError = retry.error ?? reindex.error
  const failure = document.status === "failed" ? document.processing?.failure : undefined

  const handleError = (error: unknown) => {
    if (statusFor(error) === 401) clearSessionState()
  }

  const retryDocument = () => {
    retry.mutate(
      { documentId: document.id },
      {
        onSuccess: () => refreshDocumentQueries(document.id),
        onError: handleError,
      },
    )
  }

  const reindexDocument = () => {
    reindex.mutate(
      { documentId: document.id },
      {
        onSuccess: () => refreshDocumentQueries(document.id),
        onError: handleError,
      },
    )
  }

  if (!failure && !canRetry && !canReindex && !mutationError) return null

  return (
    <div className="flex min-w-48 flex-col items-end gap-2">
      {failure && (
        <Alert variant="destructive" className="w-full py-2">
          <AlertTitle className="text-xs">Processing failed</AlertTitle>
          <AlertDescription className="text-xs">
            <span className="font-mono">{failure.code}</span>
            <span className="mt-1 block">{failure.message}</span>
          </AlertDescription>
        </Alert>
      )}
      {mutationError && (
        <p className="text-right text-xs text-destructive">{mutationErrorMessage(mutationError)}</p>
      )}
      {(canRetry || canReindex) && (
        <div className="flex flex-wrap justify-end gap-2">
          {canRetry && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={isPending}
              onClick={(event) => {
                event.stopPropagation()
                retryDocument()
              }}
            >
              {retry.isPending ? <Loader2 className="animate-spin" /> : <RotateCcw />}
              {retry.isPending ? "Retrying…" : "Retry"}
            </Button>
          )}
          {canReindex && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={isPending}
              onClick={(event) => {
                event.stopPropagation()
                reindexDocument()
              }}
            >
              {reindex.isPending ? <Loader2 className="animate-spin" /> : <RotateCcw />}
              {reindex.isPending ? "Reindexing…" : "Reindex"}
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
