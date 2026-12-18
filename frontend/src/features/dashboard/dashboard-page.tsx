import { ArrowUpRight, BookOpen, Database, UsersRound } from "lucide-react"
import { Link } from "react-router"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { buttonVariants } from "@/components/ui/button"
import { cn } from "cn"

const foundations = [
  {
    icon: UsersRound,
    title: "Members",
    description: "Invite teammates and define workspace access.",
    href: "/members",
  },
  {
    icon: Database,
    title: "Knowledge base",
    description: "Manage collections and prepare document ingestion.",
    href: "/collections",
  },
  {
    icon: BookOpen,
    title: "Retrieval",
    description: "Search and playground surfaces are not connected yet.",
  },
]

export function DashboardPage() {
  return (
    <main className="space-y-8 p-6 lg:p-8">
      <section className="relative overflow-hidden rounded-2xl border border-border/70 bg-card p-6 ring-1 ring-foreground/5 lg:p-8">
        <div className="pointer-events-none absolute -right-20 -top-24 size-64 rounded-full bg-primary/10 blur-3xl" />
        <div className="relative max-w-2xl">
          <Badge variant="outline" className="font-mono text-[11px] uppercase tracking-wider">
            Phase 1 foundation
          </Badge>
          <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">
            Your workspace is ready.
          </h1>
          <p className="mt-3 text-base leading-7 text-muted-foreground">
            Identity, access controls, and audit trails are in place. Connect your first teammate
            before the knowledge base arrives.
          </p>
          <Link to="/members" className={cn(buttonVariants({ size: "lg" }), "mt-6 gap-2")}>
            Manage members <ArrowUpRight className="size-4" />
          </Link>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3" aria-label="Phase 1 foundations">
        {foundations.map(({ icon: Icon, title, description, href }) => (
          <Card key={title} size="sm" className="min-h-40">
            <CardHeader>
              <div className="mb-2 flex size-9 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                <Icon className="size-4" />
              </div>
              <CardTitle>{title}</CardTitle>
              <CardDescription>{description}</CardDescription>
            </CardHeader>
            {href && (
              <CardContent>
                <Link to={href} className="text-sm font-medium text-primary hover:underline">
                  Open {title.toLowerCase()}
                </Link>
              </CardContent>
            )}
          </Card>
        ))}
      </section>
    </main>
  )
}
