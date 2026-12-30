import { zodResolver } from "@hookform/resolvers/zod"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import type { Collection } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

const collectionSchema = z
  .object({
    name: z.string().trim().min(1, "Enter a collection name.").max(120),
    chunk_size: z.coerce.number().int().min(128).max(2048),
    chunk_overlap: z.coerce.number().int().min(0).max(512),
  })
  .refine((values) => values.chunk_overlap < values.chunk_size, {
    message: "Overlap must be smaller than chunk size.",
    path: ["chunk_overlap"],
  })

export type CollectionValues = z.output<typeof collectionSchema>

function getCollectionErrorMessage(error: unknown): string {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return "Check the values and try again."
  }
  const response = error.response
  const status =
    response && typeof response === "object" && "status" in response ? response.status : undefined
  return status === 409
    ? "A collection with this name already exists."
    : "Check the values and try again."
}

type CollectionDialogProps = {
  collection: Collection | null
  open: boolean
  isPending: boolean
  isError: boolean
  error?: unknown
  onOpenChange: (open: boolean) => void
  onSubmit: (values: CollectionValues) => void
}

export function CollectionDialog({
  collection,
  open,
  isPending,
  isError,
  error,
  onOpenChange,
  onSubmit,
}: CollectionDialogProps) {
  const form = useForm<z.input<typeof collectionSchema>, unknown, CollectionValues>({
    resolver: zodResolver(collectionSchema),
    defaultValues: {
      name: collection?.name ?? "",
      chunk_size: collection?.chunk_size ?? 512,
      chunk_overlap: collection?.chunk_overlap ?? 64,
    },
  })

  useEffect(() => {
    form.reset({
      name: collection?.name ?? "",
      chunk_size: collection?.chunk_size ?? 512,
      chunk_overlap: collection?.chunk_overlap ?? 64,
    })
  }, [collection, form, open])

  let submitLabel = "Create collection"
  if (collection) submitLabel = "Save changes"
  if (isPending) submitLabel = "Saving…"

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{collection ? "Edit collection" : "New collection"}</DialogTitle>
          <DialogDescription>
            Set the chunking defaults that the ingestion worker will use later.
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-5" onSubmit={form.handleSubmit(onSubmit)} noValidate>
          {isError && (
            <Alert variant="destructive">
              <AlertTitle>Could not save collection</AlertTitle>
              <AlertDescription>{getCollectionErrorMessage(error)}</AlertDescription>
            </Alert>
          )}
          <div className="space-y-2">
            <Label htmlFor="collection-name">Name</Label>
            <Input id="collection-name" {...form.register("name")} />
            {form.formState.errors.name && (
              <p className="text-sm text-destructive">{form.formState.errors.name.message}</p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="chunk-size">Chunk size</Label>
              <Input id="chunk-size" type="number" {...form.register("chunk_size")} />
              <p className="text-xs text-muted-foreground">128 to 2048 tokens</p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="chunk-overlap">Chunk overlap</Label>
              <Input id="chunk-overlap" type="number" {...form.register("chunk_overlap")} />
              <p className="text-xs text-muted-foreground">Must be below chunk size</p>
            </div>
          </div>
          {form.formState.errors.chunk_overlap && (
            <p className="text-sm text-destructive">
              {form.formState.errors.chunk_overlap.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={isPending}>
              {submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
