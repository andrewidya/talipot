import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { FileUp } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import { uploadDocument, type Collection, type UploadDocumentRequest } from "@/api/generated"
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
import { Progress } from "@/components/ui/progress"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { queryClient } from "@/lib/query-client"

const MAX_FILE_SIZE = 25 * 1024 * 1024
const acceptedExtensions = [".pdf", ".docx", ".md", ".markdown", ".html", ".htm", ".txt"]
const acceptedMimeTypes: Record<string, string[]> = {
  ".pdf": ["application/pdf"],
  ".docx": [
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/zip",
  ],
  ".md": ["text/markdown", "text/plain"],
  ".markdown": ["text/markdown", "text/plain"],
  ".html": ["text/html", "application/xhtml+xml", "text/plain"],
  ".htm": ["text/html", "application/xhtml+xml", "text/plain"],
  ".txt": ["text/plain"],
}
const genericMimeTypes = new Set(["", "application/octet-stream"])

const uploadSchema = z.object({
  collection_id: z.string().min(1, "Choose a collection."),
  title: z.string().trim().max(120).optional(),
  acl_roles: z.array(z.string()).min(1, "Choose at least one access label."),
  metadata: z
    .string()
    .refine(
      (value) => value.trim() === "" || isValidJsonObject(value),
      "Metadata must be a JSON object.",
    ),
})

type UploadValues = z.infer<typeof uploadSchema>

function isValidJsonObject(value: string): boolean {
  try {
    const parsed: unknown = JSON.parse(value)
    return typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)
  } catch {
    return false
  }
}

function getFileExtension(fileName: string): string {
  const lastDot = fileName.lastIndexOf(".")
  return lastDot >= 0 ? fileName.slice(lastDot).toLowerCase() : ""
}

function isClientFileTypeAllowed(file: File): boolean {
  const allowedMimeTypes = acceptedMimeTypes[getFileExtension(file.name)]
  if (!allowedMimeTypes) return false
  const browserMime = file.type.toLowerCase().split(";", 1)[0]
  return genericMimeTypes.has(browserMime) || allowedMimeTypes.includes(browserMime)
}

function getUploadErrorMessage(error: unknown): string {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return "Check the file and collection, then try again."
  }
  const response = error.response
  const status =
    response && typeof response === "object" && "status" in response ? response.status : undefined
  if (status === 409) return "This document already exists in the selected collection."
  if (status === 413) return "The file must be smaller than 25 MiB."
  if (status === 415) return "This file type is not supported."
  return "Check the file and collection, then try again."
}

type UploadDocumentDialogProps = {
  collections: Collection[]
  aclLabels: string[]
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UploadDocumentDialog({
  collections,
  aclLabels,
  open,
  onOpenChange,
}: UploadDocumentDialogProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [uploadController, setUploadController] = useState<AbortController | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [progress, setProgress] = useState(0)
  const [successNotice, setSuccessNotice] = useState<string | null>(null)
  const upload = useMutation(
    {
      mutationFn: ({ data, signal }: { data: UploadDocumentRequest; signal: AbortSignal }) =>
        uploadDocument(data, { signal }),
    },
    queryClient,
  )
  const form = useForm<UploadValues>({
    resolver: zodResolver(uploadSchema),
    defaultValues: {
      collection_id: collections[0]?.id ?? "",
      title: "",
      acl_roles: aclLabels.includes("public") ? ["public"] : aclLabels.slice(0, 1),
      metadata: "",
    },
  })

  useEffect(() => {
    if (open) {
      form.reset({
        collection_id: collections[0]?.id ?? "",
        title: "",
        acl_roles: aclLabels.includes("public") ? ["public"] : aclLabels.slice(0, 1),
        metadata: "",
      })
    }
  }, [aclLabels, collections, form, open])

  useEffect(() => {
    if (!upload.isPending) return
    const timer = window.setInterval(() => {
      setProgress((current) => Math.min(current + 5, 90))
    }, 250)
    return () => window.clearInterval(timer)
  }, [upload.isPending])

  const selectedCollectionId = useWatch({ control: form.control, name: "collection_id" })
  const selectedAclRoles = useWatch({ control: form.control, name: "acl_roles" })
  const submitLabel = upload.isPending ? "Uploading…" : "Upload document"
  const hasInvalidFile = Boolean(
    file &&
    (file.size > MAX_FILE_SIZE ||
      !acceptedExtensions.some((extension) => file.name.toLowerCase().endsWith(extension)) ||
      !isClientFileTypeAllowed(file)),
  )

  useEffect(() => {
    return () => uploadController?.abort()
  }, [uploadController])

  const resetDialog = () => {
    setFile(null)
    setProgress(0)
    setSuccessNotice(null)
  }

  const closeDialog = () => {
    resetDialog()
    onOpenChange(false)
  }

  const cancelUpload = () => {
    if (upload.isPending) {
      uploadController?.abort()
      setUploadController(null)
      upload.reset()
      resetDialog()
      onOpenChange(false)
      return
    }
    closeDialog()
  }

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen && upload.isPending) {
      cancelUpload()
      return
    }
    if (!nextOpen) resetDialog()
    onOpenChange(nextOpen)
  }

  const chooseFile = (candidate: File | undefined) => {
    if (!candidate) return
    setFile(candidate)
  }

  const submit = (values: UploadValues) => {
    if (!file) return
    const controller = new AbortController()
    setUploadController(controller)
    setProgress(5)
    upload.mutate(
      {
        data: {
          file,
          collection_id: values.collection_id,
          title: values.title?.trim() || undefined,
          acl_roles: values.acl_roles,
          metadata: values.metadata.trim() || undefined,
        },
        signal: controller.signal,
      },
      {
        onSuccess: async (result) => {
          if (controller.signal.aborted) return
          setProgress(100)
          await queryClient.invalidateQueries({ queryKey: ["/v1/documents"] })
          if (controller.signal.aborted) return
          if (
            typeof result.data === "object" &&
            result.data !== null &&
            "deduplicated" in result.data &&
            result.data.deduplicated
          ) {
            setSuccessNotice("This document already exists. No new ingestion job was created.")
            return
          }
          closeDialog()
        },
        onSettled: () => {
          setUploadController((current) => (current === controller ? null : current))
        },
      },
    )
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Upload document</DialogTitle>
          <DialogDescription>Files are queued for asynchronous ingestion.</DialogDescription>
        </DialogHeader>
        {successNotice && <Alert>{successNotice}</Alert>}
        <form className="space-y-5" onSubmit={form.handleSubmit(submit)} noValidate>
          {upload.isError && (
            <Alert variant="destructive">
              <AlertTitle>Upload failed</AlertTitle>
              <AlertDescription>{getUploadErrorMessage(upload.error)}</AlertDescription>
            </Alert>
          )}
          <div className="space-y-2">
            <Label htmlFor="document-file">File</Label>
            <button
              type="button"
              className="flex w-full flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border p-6 text-center transition-colors hover:border-primary hover:bg-accent/40"
              onClick={() => inputRef.current?.click()}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault()
                chooseFile(event.dataTransfer.files[0])
              }}
            >
              <FileUp className="size-6 text-muted-foreground" />
              <span className="text-sm font-medium">Drop a file here or browse</span>
              <span className="text-xs text-muted-foreground">
                PDF, DOCX, Markdown, HTML, or text, up to 25 MiB
              </span>
              {file && <span className="font-mono text-xs text-primary">{file.name}</span>}
            </button>
            <Input
              ref={inputRef}
              id="document-file"
              type="file"
              className="sr-only"
              accept=".pdf,.docx,.md,.markdown,.html,.htm,.txt"
              onChange={(event) => chooseFile(event.target.files?.[0])}
            />
            {file && file.size > MAX_FILE_SIZE && (
              <p className="text-sm text-destructive">The file must be smaller than 25 MiB.</p>
            )}
            {file &&
              !acceptedExtensions.some((extension) =>
                file.name.toLowerCase().endsWith(extension),
              ) && <p className="text-sm text-destructive">This file type is not supported.</p>}
            {file &&
              acceptedExtensions.some((extension) => file.name.toLowerCase().endsWith(extension)) &&
              !isClientFileTypeAllowed(file) && (
                <p className="text-sm text-destructive">
                  The browser-reported file type does not match the file extension.
                </p>
              )}
            {!file && form.formState.isSubmitted && (
              <p className="text-sm text-destructive">Choose a file to upload.</p>
            )}
          </div>
          <div className="space-y-2">
            <Label>Collection</Label>
            <Select
              value={selectedCollectionId}
              onValueChange={(value) => {
                if (value) form.setValue("collection_id", value, { shouldValidate: true })
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Choose a collection" />
              </SelectTrigger>
              <SelectContent>
                {collections.map((collection) => (
                  <SelectItem key={collection.id} value={collection.id}>
                    {collection.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {form.formState.errors.collection_id && (
              <p className="text-sm text-destructive">
                {form.formState.errors.collection_id.message}
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="document-title">Title (optional)</Label>
            <Input id="document-title" maxLength={120} {...form.register("title")} />
          </div>
          <div className="space-y-2">
            <Label>Access labels</Label>
            <div className="grid gap-2 rounded-lg border border-border/70 p-3 sm:grid-cols-2">
              {aclLabels.map((label) => (
                <label key={label} className="flex items-center gap-2 text-sm">
                  <Checkbox
                    checked={selectedAclRoles.includes(label)}
                    onCheckedChange={(checked) => {
                      const next = checked
                        ? [...selectedAclRoles, label]
                        : selectedAclRoles.filter((selected) => selected !== label)
                      form.setValue("acl_roles", next, { shouldValidate: true })
                    }}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
            {form.formState.errors.acl_roles && (
              <p className="text-sm text-destructive">{form.formState.errors.acl_roles.message}</p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="document-metadata">Metadata JSON (optional)</Label>
            <Textarea
              id="document-metadata"
              maxLength={8192}
              className="min-h-24 font-mono text-xs"
              placeholder='{"source":"handbook"}'
              {...form.register("metadata")}
            />
            {form.formState.errors.metadata && (
              <p className="text-sm text-destructive">{form.formState.errors.metadata.message}</p>
            )}
          </div>
          {upload.isPending && (
            <div className="space-y-2" aria-live="polite">
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>Uploading file</span>
                <span>{progress}%</span>
              </div>
              <Progress value={progress} aria-label="Upload progress" />
            </div>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={cancelUpload}>
              Cancel
            </Button>
            {successNotice ? (
              <Button type="button" onClick={closeDialog}>
                Done
              </Button>
            ) : (
              <Button type="submit" disabled={upload.isPending || !file || hasInvalidFile}>
                {submitLabel}
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
