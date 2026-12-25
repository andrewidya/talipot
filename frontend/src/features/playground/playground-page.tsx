import { Search, ShieldAlert, Sparkles } from "lucide-react"
import { useEffect, useState } from "react"

import { useListCollections, useSearchContent, type SearchResult } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { PlaygroundControls } from "@/features/playground/playground-controls"
import { type SearchFormValues, usePlaygroundForm } from "@/features/playground/playground-form"
import { RetrievalResultCard } from "@/features/playground/retrieval-result-card"
import { OperationalStatus } from "@/components/rag/operational-status"

function getStatus(error: unknown): number | undefined {
  if (!error || typeof error !== "object" || !("response" in error)) return undefined
  const response = error.response
  return response && typeof response === "object" && "status" in response
    ? Number(response.status)
    : undefined
}

function getCollections(data: unknown) {
  if (!data || typeof data !== "object" || !("items" in data) || !Array.isArray(data.items)) {
    return []
  }
  return data.items
}

function getResults(data: unknown): SearchResult[] {
  if (!data || typeof data !== "object" || !("results" in data) || !Array.isArray(data.results)) {
    return []
  }
  return data.results as SearchResult[]
}

function getRerankApplied(data: unknown): boolean | undefined {
  if (!data || typeof data !== "object" || !("rerank_applied" in data)) return undefined
  return typeof data.rerank_applied === "boolean" ? data.rerank_applied : undefined
}

function SearchLoading() {
  return (
    <div className="space-y-4" aria-label="Searching authorized content">
      <Skeleton className="h-5 w-48" />
      <Skeleton className="h-48 w-full" />
      <Skeleton className="h-48 w-full" />
    </div>
  )
}

function SearchError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const status = getStatus(error)
  const title = getSearchErrorTitle(status)
  const description = getSearchErrorDescription(status)

  return (
    <Alert variant="destructive">
      <ShieldAlert />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{description}</p>
        <button
          className="mt-3 font-medium underline underline-offset-4"
          type="button"
          onClick={onRetry}
        >
          Retry search
        </button>
      </AlertDescription>
    </Alert>
  )
}

function getSearchErrorTitle(status: number | undefined): string {
  if (status === 401) return "Session expired"
  if (status === 403) return "Search access restricted"
  return "Search unavailable"
}

function getSearchErrorDescription(status: number | undefined): string {
  if (status === 401) return "Sign in again to search workspace content."
  if (status === 403) return "Your current access does not permit this search."
  if (status === 429) return "Search is rate limited. Wait a moment and try again."
  return "The retrieval service could not complete this search."
}

export function PlaygroundPage() {
  const form = usePlaygroundForm()
  const collectionsQuery = useListCollections(undefined, { query: { retry: false } })
  const search = useSearchContent()
  const [submittedRerank, setSubmittedRerank] = useState(false)
  const [isSlow, setIsSlow] = useState(false)
  const [lastValues, setLastValues] = useState<SearchFormValues | null>(null)

  useEffect(() => {
    if (!search.isPending) return
    const timer = window.setTimeout(() => setIsSlow(true), 700)
    return () => window.clearTimeout(timer)
  }, [search.isPending])

  const handleSearch = (values: SearchFormValues) => {
    setLastValues(values)
    setSubmittedRerank(values.rerank)
    setIsSlow(false)
    search.mutate({ data: values })
  }

  const retrySearch = () => {
    if (lastValues) search.mutate({ data: lastValues })
  }

  const collectionData = getCollections(collectionsQuery.data?.data)
  const results = getResults(search.data?.data)
  const rerankFallback =
    submittedRerank && search.isSuccess && getRerankApplied(search.data?.data) === false

  return (
    <main className="space-y-8 p-6 lg:p-8">
      <header className="max-w-3xl">
        <Badge variant="outline" className="gap-1 font-mono text-[11px] uppercase tracking-wider">
          <Sparkles /> Retrieval playground
        </Badge>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">
          Find the thread before you write the answer.
        </h1>
        <p className="mt-3 text-base leading-7 text-muted-foreground">
          Search only the ready chunks your session can read. Every result carries its source
          citation and ranking signals.
        </p>
      </header>
      <OperationalStatus />

      <section className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <Card className="border-border/70">
          <CardHeader className="border-b border-border/60">
            <CardTitle className="flex items-center gap-2">
              <Search className="size-4 text-primary" /> Query controls
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-6">
            {collectionsQuery.isError ? (
              <Alert className="mb-5" variant="destructive">
                <AlertTitle>Collections unavailable</AlertTitle>
                <AlertDescription>
                  Search can still run across all visible collections.
                </AlertDescription>
              </Alert>
            ) : null}
            <PlaygroundControls
              collections={collectionData}
              form={form}
              isPending={search.isPending}
              onSubmit={handleSearch}
            />
          </CardContent>
        </Card>

        <Card className="h-fit border-border/70 bg-muted/30">
          <CardHeader>
            <CardTitle className="text-sm uppercase tracking-wider">Search boundary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm text-muted-foreground">
            <p>Tenant and ACL predicates are applied in SQL before vector or keyword ranking.</p>
            <p>Queued, processing, and failed documents never enter the candidate pool.</p>
            <p className="font-mono text-xs">POOL 50 / 50 · TOP-K 8 default · MAX 50</p>
          </CardContent>
        </Card>
      </section>

      <SearchResultsPanel
        isPending={search.isPending}
        isSlow={isSlow}
        isError={search.isError}
        isSuccess={search.isSuccess}
        error={search.error}
        results={results}
        rerankFallback={rerankFallback}
        onRetry={retrySearch}
      />
    </main>
  )
}

type SearchResultsPanelProps = {
  isPending: boolean
  isSlow: boolean
  isError: boolean
  isSuccess: boolean
  error: unknown
  results: SearchResult[]
  rerankFallback: boolean
  onRetry: () => void
}

function SearchResultsPanel({
  isPending,
  isSlow,
  isError,
  isSuccess,
  error,
  results,
  rerankFallback,
  onRetry,
}: SearchResultsPanelProps) {
  if (isPending) {
    return (
      <section className="space-y-4" aria-live="polite" aria-label="Search results">
        <SearchLoading />
        {isSlow && (
          <p className="text-sm text-muted-foreground">Still searching authorized chunks...</p>
        )}
      </section>
    )
  }
  if (isError) return <SearchError error={error} onRetry={onRetry} />
  if (!isSuccess) return <SearchReady />
  if (results.length === 0) return <SearchEmpty />
  return <SearchResults results={results} rerankFallback={rerankFallback} />
}

function SearchReady() {
  return (
    <Card className="border-dashed border-border/80 bg-muted/20">
      <CardContent className="py-12 text-center">
        <Search className="mx-auto size-8 text-muted-foreground" />
        <h2 className="mt-4 font-semibold">Ready when you are</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Enter a query to inspect authorized retrieval results.
        </p>
      </CardContent>
    </Card>
  )
}

function SearchEmpty() {
  return (
    <Card className="border-dashed border-border/80 bg-muted/20">
      <CardContent className="py-12 text-center">
        <Search className="mx-auto size-8 text-muted-foreground" />
        <h2 className="mt-4 font-semibold">No authorized matches</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          Try a broader phrase or remove a collection filter.
        </p>
      </CardContent>
    </Card>
  )
}

function SearchResults({
  results,
  rerankFallback,
}: {
  results: SearchResult[]
  rerankFallback: boolean
}) {
  const resultLabel = results.length === 1 ? "result" : "results"
  return (
    <section className="space-y-4" aria-live="polite" aria-label="Search results">
      {rerankFallback && (
        <Alert>
          <AlertTitle>Reranking was not applied</AlertTitle>
          <AlertDescription>
            Showing the safe RRF ordering because the optional reranker was unavailable.
          </AlertDescription>
        </Alert>
      )}
      <div>
        <h2 className="font-semibold">Authorized matches</h2>
        <p className="text-sm text-muted-foreground">
          {results.length} {resultLabel} returned.
        </p>
      </div>
      <div className="space-y-4">
        {results.map((result) => (
          <RetrievalResultCard key={result.chunk_id} result={result} />
        ))}
      </div>
    </section>
  )
}
