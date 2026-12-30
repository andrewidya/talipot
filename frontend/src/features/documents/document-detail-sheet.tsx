import { useGetDocument, type Document, type Role } from "@/api/generated"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { IngestionStatusBadge } from "@/components/rag/ingestion-status-badge"
import { DocumentChunkInspector } from "@/features/documents/document-chunk-inspector"
import { DocumentDeleteDialog } from "@/features/documents/document-delete-dialog"
import { canDeleteDocument } from "@/features/documents/document-permissions"

type DocumentDetailSheetProps = {
  document: Document | null
  open: boolean
  role?: Role
  sessionAclRoles?: string[]
  onDeleted?: (documentId: string) => void
  onOpenChange: (open: boolean) => void
}

export function DocumentDetailSheet({
  document,
  open,
  role,
  sessionAclRoles = [],
  onDeleted = () => undefined,
  onOpenChange,
}: DocumentDetailSheetProps) {
  const detail = useGetDocument(document?.id ?? "", {
    query: { enabled: open && document !== null, retry: false },
  })
  const detailDocument =
    detail.data?.data && "id" in detail.data.data ? detail.data.data : undefined
  const selected = detail.isError ? null : (detailDocument ?? document)

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{selected?.title ?? "Document details"}</SheetTitle>
          <SheetDescription>Metadata and ingestion information.</SheetDescription>
          {selected && canDeleteDocument(selected, role, sessionAclRoles) && (
            <DocumentDeleteDialog
              document={selected}
              role={role}
              sessionAclRoles={sessionAclRoles}
              onDeleted={onDeleted}
            />
          )}
        </SheetHeader>
        <div className="space-y-6 px-4 pb-6">
          {detail.isPending && <Skeleton className="h-48 w-full" />}
          {detail.isError && (
            <p className="text-sm text-destructive">Document is hidden or no longer available.</p>
          )}
          {selected && !detail.isPending && (
            <>
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm text-muted-foreground">Ingestion status</span>
                <IngestionStatusBadge status={selected.status} />
              </div>
              <dl className="grid gap-4 rounded-xl border border-border/70 p-4 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-muted-foreground">Original filename</dt>
                  <dd className="mt-1 break-all font-mono text-xs">{selected.original_filename}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">MIME type</dt>
                  <dd className="mt-1 font-mono text-xs">{selected.mime_type}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Size</dt>
                  <dd className="mt-1 font-mono text-xs">
                    {selected.size_bytes.toLocaleString()} bytes
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Document ID</dt>
                  <dd className="mt-1 break-all font-mono text-xs">{selected.id}</dd>
                </div>
              </dl>
              <div>
                <h3 className="text-sm font-medium">Metadata</h3>
                <pre className="mt-2 overflow-x-auto rounded-xl bg-muted p-4 font-mono text-xs leading-6">
                  {JSON.stringify(selected.metadata, null, 2)}
                </pre>
              </div>
              <DocumentChunkInspector
                key={`${selected.id}:${open}`}
                documentId={selected.id}
                open={open}
              />
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
