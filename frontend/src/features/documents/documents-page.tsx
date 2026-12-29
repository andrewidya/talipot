import { FileUp } from "lucide-react"
import { useEffect, useRef, useState } from "react"

import {
  useListAclLabels,
  useGetSession,
  useListCollections,
  useListDocuments,
  type Collection,
  type AclLabel,
  type Document,
  type Role,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { DocumentDetailSheet } from "@/features/documents/document-detail-sheet"
import { DocumentDeleteDialog } from "@/features/documents/document-delete-dialog"
import { DocumentProcessingActions } from "@/features/documents/document-processing-actions"
import { UploadDocumentDialog } from "@/features/documents/upload-document-dialog"
import { IngestionStatusBadge } from "@/components/rag/ingestion-status-badge"
import { OperationalStatus } from "@/components/rag/operational-status"

const STATUS_POLL_INTERVAL_MS = 5_000
const MAX_STATUS_POLLS = 12

function getItems<T>(data: unknown): T[] {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return data.items as T[]
}

function getRole(data: unknown): Role | undefined {
  if (!data || typeof data !== "object" || !("role" in data)) return undefined
  const role = data.role
  return role === "owner" || role === "admin" || role === "editor" || role === "viewer"
    ? role
    : undefined
}

function getAclRoles(data: unknown): string[] {
  if (!data || typeof data !== "object" || !("acl_roles" in data)) return []
  return Array.isArray(data.acl_roles)
    ? data.acl_roles.filter((role): role is string => typeof role === "string")
    : []
}

function getAclLabels(data: unknown): string[] {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return (data.items as AclLabel[]).map((label) => label.name)
}

function canUpload(role?: Role): boolean {
  return role === "owner" || role === "admin" || role === "editor"
}

function isActiveStatus(document: Document): boolean {
  return document.status === "queued" || document.status === "processing"
}

function statusFor(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function documentErrorTitle(isExpired: boolean, isForbidden: boolean): string {
  if (isExpired) return "Session expired"
  if (isForbidden) return "Documents access restricted"
  return "Documents unavailable"
}

function documentErrorDescription(isExpired: boolean, isForbidden: boolean): string {
  if (isExpired) return "Sign in again to continue."
  if (isForbidden) return "Your role cannot view document metadata."
  return "Try refreshing the page."
}

function DocumentsLoading() {
  return (
    <main className="space-y-6 p-6 lg:p-8">
      <Skeleton className="h-12 w-64" />
      <Skeleton className="h-72 w-full" />
    </main>
  )
}

function DocumentsTable({
  documents,
  role,
  sessionAclRoles,
  onSelect,
  onDeleted,
}: {
  documents: Document[]
  role?: Role
  sessionAclRoles: string[]
  onSelect: (document: Document) => void
  onDeleted: (documentId: string) => void
}) {
  return (
    <div className="overflow-hidden rounded-xl border border-border/70 bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Document</TableHead>
            <TableHead>Type</TableHead>
            <TableHead>Size</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Uploaded</TableHead>
            <TableHead className="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {documents.map((document) => (
            <TableRow
              key={document.id}
              className="cursor-pointer"
              onClick={() => onSelect(document)}
            >
              <TableCell>
                <div className="font-medium">{document.title}</div>
                <div className="max-w-xs truncate font-mono text-xs text-muted-foreground">
                  {document.original_filename}
                </div>
              </TableCell>
              <TableCell className="font-mono text-xs">{document.mime_type}</TableCell>
              <TableCell className="font-mono text-xs">
                {document.size_bytes.toLocaleString()} B
              </TableCell>
              <TableCell>
                <IngestionStatusBadge status={document.status} />
              </TableCell>
              <TableCell className="text-muted-foreground">
                {new Date(document.created_at).toLocaleDateString()}
              </TableCell>
              <TableCell onClick={(event) => event.stopPropagation()}>
                <div className="flex flex-wrap justify-end gap-2">
                  <DocumentProcessingActions document={document} role={role} />
                  <DocumentDeleteDialog
                    document={document}
                    role={role}
                    sessionAclRoles={sessionAclRoles}
                    onDeleted={onDeleted}
                  />
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

export function DocumentsPage() {
  const statusPollCount = useRef(0)
  const session = useGetSession()
  const documents = useListDocuments(undefined, {
    query: {
      retry: false,
      refetchInterval: (query) => {
        const items = getItems<Document>(query.state.data?.data)
        const hasActiveDocuments = items.some(isActiveStatus)
        if (!hasActiveDocuments) {
          statusPollCount.current = 0
          return false
        }
        if (statusPollCount.current >= MAX_STATUS_POLLS) return false
        statusPollCount.current += 1
        return STATUS_POLL_INTERVAL_MS
      },
      refetchIntervalInBackground: true,
    },
  })
  const collections = useListCollections(undefined, { query: { retry: false } })
  const aclLabels = useListAclLabels({ query: { retry: false } })
  const [uploadOpen, setUploadOpen] = useState(false)
  const [selected, setSelected] = useState<Document | null>(null)
  const role = getRole(session.data?.data)
  const sessionAclRoles = getAclRoles(session.data?.data)
  const documentItems = getItems<Document>(documents.data?.data)
  const collectionItems = getItems<Collection>(collections.data?.data)
  const allAclLabels = getAclLabels(aclLabels.data?.data)
  const hasActiveDocuments = documentItems.some(isActiveStatus)
  const availableAclLabels =
    role === "owner" || role === "admin"
      ? allAclLabels
      : allAclLabels.filter((label) => sessionAclRoles.includes(label))

  useEffect(() => {
    if (!hasActiveDocuments) statusPollCount.current = 0
  }, [hasActiveDocuments])

  function handleDocumentDeleted(documentId: string) {
    setSelected((current) => (current?.id === documentId ? null : current))
  }

  if (documents.isPending || collections.isPending || aclLabels.isPending || session.isPending) {
    return <DocumentsLoading />
  }
  if (documents.isError || collections.isError || aclLabels.isError || session.isError) {
    const forbidden =
      statusFor(documents.error) === 403 ||
      statusFor(collections.error) === 403 ||
      statusFor(aclLabels.error) === 403 ||
      statusFor(session.error) === 403
    const expired =
      statusFor(documents.error) === 401 ||
      statusFor(collections.error) === 401 ||
      statusFor(aclLabels.error) === 401 ||
      statusFor(session.error) === 401
    return (
      <main className="p-6 lg:p-8">
        <Alert variant="destructive">
          <AlertTitle>{documentErrorTitle(expired, forbidden)}</AlertTitle>
          <AlertDescription>
            <p>{documentErrorDescription(expired, forbidden)}</p>
            <Button
              className="mt-4"
              variant="outline"
              onClick={() => {
                void documents.refetch()
                void collections.refetch()
                void aclLabels.refetch()
                void session.refetch()
              }}
            >
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      </main>
    )
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <Badge variant="outline" className="font-mono text-[11px] uppercase tracking-wider">
            Knowledge base
          </Badge>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight">Documents</h1>
          <p className="mt-2 max-w-xl text-sm text-muted-foreground">
            Upload source material and inspect its ingestion metadata.
          </p>
        </div>
        <OperationalStatus />
        {canUpload(role) && (
          <Button disabled={collectionItems.length === 0} onClick={() => setUploadOpen(true)}>
            <FileUp />
            Upload document
          </Button>
        )}
      </header>
      {collectionItems.length === 0 && (
        <Alert>
          <AlertTitle>Create a collection first</AlertTitle>
          <AlertDescription>Documents must belong to a collection before upload.</AlertDescription>
        </Alert>
      )}
      {documentItems.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-12 text-center">
          <h2 className="font-medium">No documents yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Upload a source file to start ingestion.
          </p>
        </div>
      ) : (
        <DocumentsTable
          documents={documentItems}
          role={role}
          sessionAclRoles={sessionAclRoles}
          onSelect={setSelected}
          onDeleted={handleDocumentDeleted}
        />
      )}
      <UploadDocumentDialog
        collections={collectionItems}
        aclLabels={availableAclLabels}
        open={uploadOpen}
        onOpenChange={setUploadOpen}
      />
      <DocumentDetailSheet
        document={selected}
        open={selected !== null}
        role={role}
        sessionAclRoles={sessionAclRoles}
        onDeleted={handleDocumentDeleted}
        onOpenChange={(open) => !open && setSelected(null)}
      />
    </main>
  )
}
