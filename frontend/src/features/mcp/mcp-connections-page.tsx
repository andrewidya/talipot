import { useGetMcpInfo, useGetSession } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { OperationalStatus } from "@/components/rag/operational-status"

function CopyButton({ value }: { value: string }) {
  return (
    <Button variant="outline" size="sm" onClick={() => void navigator.clipboard.writeText(value)}>
      Copy
    </Button>
  )
}

export function McpConnectionsPage() {
  const session = useGetSession()
  const info = useGetMcpInfo()

  if (session.isPending || info.isPending) {
    return (
      <main className="space-y-6 p-6">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-56 w-full" />
      </main>
    )
  }
  if (session.isError || info.isError) {
    const forbidden = info.error?.response?.status === 403
    return (
      <main className="p-6">
        <Alert variant="destructive">
          <AlertTitle>
            {forbidden ? "MCP access restricted" : "MCP information unavailable"}
          </AlertTitle>
          <AlertDescription>
            {forbidden
              ? "Only workspace owners and admins can view connection guidance."
              : "Try again later."}
          </AlertDescription>
        </Alert>
      </main>
    )
  }

  const details = info.data?.data
  if (!details || !("endpoint" in details)) {
    return (
      <main className="p-6">
        <Alert>
          <AlertTitle>No MCP connection details</AlertTitle>
          <AlertDescription>
            Connection guidance is not configured for this workspace.
          </AlertDescription>
        </Alert>
      </main>
    )
  }
  const envSnippet = `${details.url_env}=${details.endpoint}\n${details.api_key_env}=<paste-your-api-key>`

  return (
    <main className="space-y-6 p-6">
      <header>
        <p className="text-sm text-muted-foreground">External agents</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">MCP Connections</h1>
        <p className="mt-2 max-w-xl text-sm text-muted-foreground">
          Connect an MCP client through the authenticated Streamable HTTP endpoint or the stdio
          proxy.
        </p>
      </header>
      <OperationalStatus />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Streamable HTTP</CardTitle>
            <CardDescription>
              Use a generated API key in the Authorization bearer header.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center justify-between gap-3 rounded-md border border-border bg-muted/30 p-3">
              <code className="break-all font-mono text-xs">{details.endpoint}</code>
              <CopyButton value={details.endpoint} />
            </div>
            <p className="text-xs text-muted-foreground">
              The console never embeds or displays an API key on this page.
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>stdio proxy</CardTitle>
            <CardDescription>
              Run the HTTP-proxying module locally. Credentials are read only from environment
              variables.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-start justify-between gap-3 rounded-md border border-border bg-muted/30 p-3">
              <code className="whitespace-pre-wrap break-all font-mono text-xs">
                {details.stdio_command}
              </code>
              <CopyButton value={details.stdio_command} />
            </div>
            <div className="flex items-start justify-between gap-3 rounded-md border border-border bg-muted/30 p-3">
              <code className="whitespace-pre-wrap break-all font-mono text-xs">{envSnippet}</code>
              <CopyButton value={envSnippet} />
            </div>
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
