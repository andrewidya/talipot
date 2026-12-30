import { Plus, Settings2, Trash2 } from "lucide-react"
import { useState } from "react"

import {
  useCreateCollection,
  useDeleteCollection,
  useGetSession,
  useListCollections,
  useUpdateCollection,
  type Collection,
  type Role,
} from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { CollectionDialog, type CollectionValues } from "@/features/collections/collection-dialog"
import { OperationalStatus } from "@/components/rag/operational-status"
import { queryClient } from "@/lib/query-client"

function canMutate(role?: Role): boolean {
  return role === "owner" || role === "admin" || role === "editor"
}

function canDelete(role?: Role): boolean {
  return role === "owner" || role === "admin"
}

function getSessionRole(data: unknown): Role | undefined {
  if (!data || typeof data !== "object" || !("role" in data)) return undefined
  const role = data.role
  return role === "owner" || role === "admin" || role === "editor" || role === "viewer"
    ? role
    : undefined
}

function getCollections(data: unknown): Collection[] {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return data.items as Collection[]
}

function statusFor(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function deleteErrorMessage(error: unknown): string {
  return statusFor(error) === 409
    ? "This collection cannot be deleted while it contains documents."
    : "Could not delete this collection."
}

function collectionErrorTitle(isExpired: boolean, isForbidden: boolean): string {
  if (isExpired) return "Session expired"
  if (isForbidden) return "Collections access restricted"
  return "Collections unavailable"
}

function collectionErrorDescription(isExpired: boolean, isForbidden: boolean): string {
  if (isExpired) return "Sign in again to continue."
  if (isForbidden) return "Your role cannot view collections."
  return "Try refreshing the page."
}

function CollectionsLoading() {
  return (
    <main className="space-y-6 p-6 lg:p-8">
      <Skeleton className="h-12 w-64" />
      <Skeleton className="h-72 w-full" />
    </main>
  )
}

function CollectionsTable({
  collections,
  canEdit,
  canRemove,
  onEdit,
  onDelete,
}: {
  collections: Collection[]
  canEdit: boolean
  canRemove: boolean
  onEdit: (collection: Collection) => void
  onDelete: (collection: Collection) => void
}) {
  return (
    <div className="overflow-hidden rounded-xl border border-border/70 bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Name</TableHead>
            <TableHead>Chunk size</TableHead>
            <TableHead>Overlap</TableHead>
            <TableHead>Created</TableHead>
            <TableHead className="text-right">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {collections.map((collection) => (
            <TableRow key={collection.id}>
              <TableCell>
                <div className="font-medium">{collection.name}</div>
                <div className="font-mono text-xs text-muted-foreground">{collection.id}</div>
              </TableCell>
              <TableCell className="font-mono">{collection.chunk_size}</TableCell>
              <TableCell className="font-mono">{collection.chunk_overlap}</TableCell>
              <TableCell className="text-muted-foreground">
                {new Date(collection.created_at).toLocaleDateString()}
              </TableCell>
              <TableCell>
                <div className="flex justify-end gap-2">
                  {canEdit && (
                    <Button variant="outline" size="sm" onClick={() => onEdit(collection)}>
                      <Settings2 />
                      Edit
                    </Button>
                  )}
                  {canRemove && (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Delete ${collection.name}`}
                      onClick={() => onDelete(collection)}
                    >
                      <Trash2 />
                    </Button>
                  )}
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

export function CollectionsPage() {
  const session = useGetSession()
  const collections = useListCollections(undefined, { query: { retry: false } })
  const create = useCreateCollection()
  const update = useUpdateCollection()
  const remove = useDeleteCollection()
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editing, setEditing] = useState<Collection | null>(null)
  const [deleting, setDeleting] = useState<Collection | null>(null)
  const role = getSessionRole(session.data?.data)
  const items = getCollections(collections.data?.data)
  const isMutating = create.isPending || update.isPending

  if (collections.isPending || session.isPending) return <CollectionsLoading />
  if (collections.isError || session.isError) {
    const forbidden = statusFor(collections.error) === 403 || statusFor(session.error) === 403
    const expired = statusFor(collections.error) === 401 || statusFor(session.error) === 401
    return (
      <main className="p-6 lg:p-8">
        <Alert variant="destructive">
          <AlertTitle>{collectionErrorTitle(expired, forbidden)}</AlertTitle>
          <AlertDescription>
            <p>{collectionErrorDescription(expired, forbidden)}</p>
            <Button
              className="mt-4"
              variant="outline"
              onClick={() => {
                void collections.refetch()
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

  const openCreate = () => {
    setEditing(null)
    setDialogOpen(true)
  }

  const submitCollection = (values: CollectionValues) => {
    const onSuccess = async () => {
      await queryClient.invalidateQueries({ queryKey: ["/v1/collections"] })
      setDialogOpen(false)
    }
    if (editing) {
      update.mutate({ collectionId: editing.id, data: values }, { onSuccess })
    } else {
      create.mutate({ data: values }, { onSuccess })
    }
  }

  return (
    <main className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <Badge variant="outline" className="font-mono text-[11px] uppercase tracking-wider">
            Knowledge base
          </Badge>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight">Collections</h1>
          <p className="mt-2 max-w-xl text-sm text-muted-foreground">
            Shape how documents will be chunked when the ingestion worker is enabled.
          </p>
        </div>
        <OperationalStatus />
        {canMutate(role) && (
          <Button onClick={openCreate}>
            <Plus />
            New collection
          </Button>
        )}
      </header>
      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-12 text-center">
          <h2 className="font-medium">No collections yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Create a collection before uploading your first document.
          </p>
          {canMutate(role) && (
            <Button className="mt-5" variant="outline" onClick={openCreate}>
              Create the first collection
            </Button>
          )}
        </div>
      ) : (
        <CollectionsTable
          collections={items}
          canEdit={canMutate(role)}
          canRemove={canDelete(role)}
          onEdit={(collection) => {
            setEditing(collection)
            setDialogOpen(true)
          }}
          onDelete={setDeleting}
        />
      )}
      <CollectionDialog
        collection={editing}
        open={dialogOpen}
        isPending={isMutating}
        isError={create.isError || update.isError}
        error={create.error ?? update.error}
        onOpenChange={setDialogOpen}
        onSubmit={submitCollection}
      />
      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete {deleting?.name}?</DialogTitle>
            <DialogDescription>
              Collections with documents cannot be deleted. This action is server-confirmed.
            </DialogDescription>
          </DialogHeader>
          {remove.isError && (
            <p className="text-sm text-destructive">{deleteErrorMessage(remove.error)}</p>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={remove.isPending || !deleting}
              onClick={() =>
                deleting &&
                remove.mutate(
                  { collectionId: deleting.id },
                  {
                    onSuccess: async () => {
                      await queryClient.invalidateQueries({ queryKey: ["/v1/collections"] })
                      setDeleting(null)
                    },
                  },
                )
              }
            >
              {remove.isPending ? "Deleting…" : "Delete collection"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  )
}
