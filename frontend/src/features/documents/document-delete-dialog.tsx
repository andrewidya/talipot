import { Trash2 } from "lucide-react"
import { useState } from "react"

import {
  getGetDocumentQueryKey,
  useDeleteDocument,
  type Document,
  type Role,
} from "@/api/generated"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { clearSessionState } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"
import { canDeleteDocument } from "@/features/documents/document-permissions"

type DocumentDeleteDialogProps = {
  document: Document
  role?: Role
  sessionAclRoles: string[]
  onDeleted: (documentId: string) => void
}

function statusFor(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function deleteErrorMessage(error: unknown): string {
  const status = statusFor(error)
  if (status === 401) return "Session expired. Sign in again to continue."
  if (status === 403) return "Your role cannot delete this document."
  if (status === 404) return "This document is no longer available."
  return "Could not delete this document. Try again."
}

export function DocumentDeleteDialog({
  document,
  role,
  sessionAclRoles,
  onDeleted,
}: DocumentDeleteDialogProps) {
  const [open, setOpen] = useState(false)
  const canDelete = canDeleteDocument(document, role, sessionAclRoles)
  const remove = useDeleteDocument({
    mutation: {
      onSuccess: async () => {
        await queryClient.invalidateQueries({ queryKey: ["/v1/documents"] })
        await queryClient.invalidateQueries({
          queryKey: getGetDocumentQueryKey(document.id),
        })
        setOpen(false)
        onDeleted(document.id)
      },
      onError: (error) => {
        if (statusFor(error) === 401) clearSessionState()
      },
    },
  })

  if (!canDelete) return null

  return (
    <>
      <Button
        type="button"
        size="sm"
        variant="ghost"
        aria-label={`Delete ${document.title}`}
        onClick={() => setOpen(true)}
      >
        <Trash2 />
        Delete
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete {document.title}?</DialogTitle>
            <DialogDescription>
              This permanently removes the document, ingestion data, and its private source file.
              This action cannot be undone.
            </DialogDescription>
          </DialogHeader>
          {remove.isError && (
            <p className="text-sm text-destructive">{deleteErrorMessage(remove.error)}</p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate({ documentId: document.id })}
            >
              {remove.isPending ? "Deleting…" : "Delete document"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
