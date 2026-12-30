import { zodResolver } from "@hookform/resolvers/zod"
import { useState } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import { ApiKeyScope, useCreateApiKey, type ApiKeyScope as ApiKeyScopeValue } from "@/api/generated"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

const schema = z.object({
  name: z.string().trim().min(1).max(120),
  scopes: z.array(z.enum([ApiKeyScope.read, ApiKeyScope.ingest])).min(1),
  acl_roles: z.array(z.string().trim().min(1).max(64)).min(1).max(64),
  expires_at: z.string().optional(),
})

type Values = z.infer<typeof schema>

type ApiKeyCreateDialogProps = {
  labels: string[]
  onCreated: () => void
}

function isCreatedSecret(value: unknown): value is { secret: string } {
  return (
    typeof value === "object" &&
    value !== null &&
    "secret" in value &&
    typeof value.secret === "string"
  )
}

export function ApiKeyCreateDialog({ labels, onCreated }: ApiKeyCreateDialogProps) {
  const [open, setOpen] = useState(false)
  const [selectedLabels, setSelectedLabels] = useState<string[]>(labels.slice(0, 1))
  const create = useCreateApiKey()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", scopes: [ApiKeyScope.read], acl_roles: labels.slice(0, 1) },
  })
  const selectedScopes = useWatch({ control: form.control, name: "scopes" })
  const created = isCreatedSecret(create.data?.data) ? create.data.data : undefined

  const toggleScope = (scope: ApiKeyScopeValue, checked: boolean) => {
    const current = form.getValues("scopes")
    form.setValue(
      "scopes",
      checked ? [...new Set([...current, scope])] : current.filter((item) => item !== scope),
      { shouldValidate: true },
    )
  }

  const toggleLabel = (label: string, checked: boolean) => {
    const next = checked
      ? [...new Set([...selectedLabels, label])]
      : selectedLabels.filter((item) => item !== label)
    setSelectedLabels(next)
    form.setValue("acl_roles", next, { shouldValidate: true })
  }

  const submit = (values: Values) => {
    create.mutate(
      {
        data: {
          name: values.name,
          scopes: values.scopes,
          acl_roles: selectedLabels,
          expires_at: values.expires_at
            ? new Date(`${values.expires_at}T23:59:59Z`).toISOString()
            : null,
        },
      },
      { onSuccess: onCreated },
    )
  }

  const close = () => {
    setOpen(false)
    create.reset()
    form.reset({ name: "", scopes: [ApiKeyScope.read], acl_roles: labels.slice(0, 1) })
    setSelectedLabels(labels.slice(0, 1))
  }

  return (
    <Dialog open={open} onOpenChange={(nextOpen) => (nextOpen ? setOpen(true) : close())}>
      <DialogTrigger render={<Button>Create API key</Button>} />
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{created ? "API key created" : "Create API key"}</DialogTitle>
          <DialogDescription>
            {created
              ? "Copy this secret now. It will not be shown again."
              : "Grant only the scopes and ACL labels this integration needs."}
          </DialogDescription>
        </DialogHeader>
        {created ? (
          <div className="space-y-3">
            <Input
              readOnly
              value={created.secret}
              className="font-mono text-xs"
              aria-label="API key secret"
            />
            <Button
              className="w-full"
              onClick={() => void navigator.clipboard.writeText(created.secret)}
            >
              Copy secret
            </Button>
            <DialogFooter>
              <Button onClick={close}>Done</Button>
            </DialogFooter>
          </div>
        ) : (
          <form className="space-y-4" onSubmit={form.handleSubmit(submit)} noValidate>
            {create.isError && (
              <p className="text-sm text-destructive">Unable to create the API key.</p>
            )}
            <div className="space-y-2">
              <Label htmlFor="api-key-name">Name</Label>
              <Input id="api-key-name" {...form.register("name")} />
            </div>
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">Scopes</legend>
              {([ApiKeyScope.read, ApiKeyScope.ingest] as const).map((scope) => (
                <label key={scope} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedScopes.includes(scope)}
                    onChange={(event) => toggleScope(scope, event.target.checked)}
                  />
                  <span className="font-mono">{scope}</span>
                </label>
              ))}
            </fieldset>
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">ACL labels</legend>
              <div className="rounded-md border border-border p-3">
                {labels.map((label) => (
                  <label key={label} className="flex items-center gap-2 py-1 text-sm">
                    <input
                      type="checkbox"
                      checked={selectedLabels.includes(label)}
                      onChange={(event) => toggleLabel(label, event.target.checked)}
                    />
                    <span className="font-mono">{label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="space-y-2">
              <Label htmlFor="api-key-expiry">Expires on (optional)</Label>
              <Input id="api-key-expiry" type="date" {...form.register("expires_at")} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={close}>
                Cancel
              </Button>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? "Creating…" : "Create key"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
