import type { UseFormReturn } from "react-hook-form"

import type { Collection } from "@/api/generated"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import type { SearchFormInput, SearchFormValues } from "@/features/playground/playground-form"

type PlaygroundControlsProps = {
  collections: Collection[]
  form: UseFormReturn<SearchFormInput, unknown, SearchFormValues>
  isPending: boolean
  onSubmit: (values: SearchFormValues) => void
}

export function PlaygroundControls({
  collections,
  form,
  isPending,
  onSubmit,
}: PlaygroundControlsProps) {
  const selectedCollectionIds = form.watch("collection_ids")

  const toggleCollection = (collectionId: string, checked: boolean) => {
    const nextIds = checked
      ? [...selectedCollectionIds, collectionId]
      : selectedCollectionIds.filter((id) => id !== collectionId)
    form.setValue("collection_ids", nextIds, { shouldDirty: true, shouldValidate: true })
  }

  return (
    <form className="space-y-6" onSubmit={form.handleSubmit(onSubmit)} noValidate>
      <div className="space-y-2">
        <Label htmlFor="retrieval-query">Search query</Label>
        <Textarea
          id="retrieval-query"
          className="min-h-28 resize-y"
          placeholder="Ask for a policy, runbook, or project detail..."
          {...form.register("query")}
        />
        <p className="text-xs text-muted-foreground">
          Up to 2,000 characters. Search runs only after submit.
        </p>
        {form.formState.errors.query && (
          <p className="text-sm text-destructive">{form.formState.errors.query.message}</p>
        )}
      </div>

      <div className="space-y-3">
        <div>
          <Label>Collections</Label>
          <p className="mt-1 text-xs text-muted-foreground">
            Leave empty to search every visible collection.
          </p>
        </div>
        {collections.length === 0 ? (
          <p className="rounded-lg border border-dashed border-border p-3 text-sm text-muted-foreground">
            No collections are available yet.
          </p>
        ) : (
          <div className="grid gap-2 sm:grid-cols-2">
            {collections.map((collection) => (
              <label
                key={collection.id}
                className="flex items-center gap-3 rounded-lg border border-border/70 px-3 py-2 text-sm hover:bg-muted/50"
              >
                <Checkbox
                  checked={selectedCollectionIds.includes(collection.id)}
                  onCheckedChange={(checked) => toggleCollection(collection.id, checked === true)}
                  aria-label={collection.name}
                />
                <span className="min-w-0">
                  <span className="block truncate font-medium">{collection.name}</span>
                  <span className="block truncate font-mono text-[11px] text-muted-foreground">
                    {collection.id}
                  </span>
                </span>
              </label>
            ))}
          </div>
        )}
        {form.formState.errors.collection_ids && (
          <p className="text-sm text-destructive">Select no more than 20 collections.</p>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="retrieval-top-k">Results</Label>
          <Input id="retrieval-top-k" type="number" min={1} max={50} {...form.register("top_k")} />
          <p className="text-xs text-muted-foreground">Between 1 and 50 results.</p>
        </div>
        <label className="flex items-start gap-3 rounded-lg border border-border/70 p-3 text-sm">
          <Checkbox
            checked={form.watch("rerank")}
            onCheckedChange={(checked) =>
              form.setValue("rerank", checked === true, { shouldDirty: true })
            }
            aria-label="Enable reranking"
          />
          <span>
            <span className="block font-medium">Rerank results</span>
            <span className="mt-1 block text-xs text-muted-foreground">
              Apply the optional cross-encoder to the top candidate pool.
            </span>
          </span>
        </label>
      </div>

      <Button type="submit" className="w-full sm:w-auto" disabled={isPending}>
        {isPending ? "Searching..." : "Search authorized content"}
      </Button>
    </form>
  )
}
