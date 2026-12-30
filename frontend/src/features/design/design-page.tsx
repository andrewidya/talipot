import { CheckCircle2 } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

const colors = [
  ["teal-100", "var(--rb-teal-100)"],
  ["teal-400", "var(--rb-teal-400)"],
  ["teal-600", "var(--rb-teal-600)"],
  ["neutral-100", "var(--rb-neutral-100)"],
  ["neutral-700", "var(--rb-neutral-700)"],
  ["amber-500", "var(--rb-amber-500)"],
  ["rose-500", "var(--rb-rose-500)"],
] as const

export function DesignPage() {
  return (
    <main className="min-h-screen space-y-10 bg-background p-6 lg:p-10">
      <header className="max-w-2xl">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-primary">/_design</p>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight">Interface inventory</h1>
        <p className="mt-2 text-muted-foreground">
          A development-only view of the Phase 1 tokens and reusable primitives.
        </p>
      </header>

      <section className="space-y-4" aria-labelledby="color-tokens">
        <div>
          <h2 id="color-tokens" className="text-lg font-medium">
            Color tokens
          </h2>
          <p className="text-sm text-muted-foreground">
            Teal carries ready-state emphasis; amber and rose reserve attention.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {colors.map(([name, color]) => (
            <div
              key={name}
              className="flex items-center gap-3 rounded-xl border border-border/70 bg-card p-3"
            >
              <span
                className="size-8 rounded-lg ring-1 ring-foreground/10"
                style={{ backgroundColor: color }}
              />
              <span className="font-mono text-xs text-muted-foreground">--rb-{name}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1fr_1.2fr]" aria-labelledby="primitive-states">
        <Card>
          <CardHeader>
            <CardTitle id="primitive-states">Primitive states</CardTitle>
            <CardDescription>
              Actions, statuses, and feedback stay compact and explicit.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="flex flex-wrap gap-2">
              <Button>Primary action</Button>
              <Button variant="outline">Secondary</Button>
              <Button variant="destructive">Remove</Button>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge>
                <CheckCircle2 /> Ready
              </Badge>
              <Badge variant="secondary">Pending</Badge>
              <Badge variant="destructive">Failed</Badge>
              <Badge variant="outline">Viewer</Badge>
            </div>
            <Alert>
              <AlertTitle>Workspace signal</AlertTitle>
              <AlertDescription>All Phase 1 identity services are connected.</AlertDescription>
            </Alert>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Loading state</CardTitle>
            <CardDescription>
              Use structure-preserving skeletons while a query resolves.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-4/5" />
          </CardContent>
        </Card>
      </section>
    </main>
  )
}
