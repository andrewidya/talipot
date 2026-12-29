import { expect, type Page, type Route } from "@playwright/test"

type SyntheticOptions = {
  role?: "owner" | "admin" | "editor" | "viewer"
  sessionStatus?: 200 | 401
  delayedCollectionMutation?: boolean
}

const workspace = {
  id: "tenant-a",
  name: "Synthetic Workspace A",
  slug: "synthetic-a",
}

const collection = {
  id: "collection-a",
  name: "Release Knowledge",
  chunk_size: 512,
  chunk_overlap: 64,
  created_at: "2026-12-29T00:00:00Z",
}

const document = {
  id: "document-a",
  collection_id: collection.id,
  title: "Release Guide",
  original_filename: "release-guide.txt",
  mime_type: "text/plain",
  size_bytes: 32,
  status: "ready",
  allowed_roles: ["public"],
  metadata: { synthetic: true },
  created_at: "2026-12-29T00:00:00Z",
}

async function json(route: Route, status: number, body: unknown): Promise<void> {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

export async function installSyntheticApi(
  page: Page,
  options: SyntheticOptions = {},
): Promise<void> {
  const role = options.role ?? "owner"
  const sessionStatus = options.sessionStatus ?? 200
  let collections = role === "viewer" ? [collection] : []
  let documents = role === "viewer" ? [document] : []
  let keys = []

  await page.route("**/v1/**", async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname

    if (path === "/v1/auth/session" && request.method() === "GET") {
      if (sessionStatus === 401) {
        await json(route, 401, { error: { code: "unauthenticated", message: "Authentication is required." } })
        return
      }
      await json(route, 200, {
        user: { id: "user-a", email: "owner@example.test", display_name: "Owner" },
        workspace,
        role,
        acl_roles: ["public", "eng"],
      })
      return
    }
    if (path === "/v1/auth/csrf" && request.method() === "GET") {
      await json(route, 200, { csrf_token: "synthetic-csrf-token" })
      return
    }
    if (path === "/v1/auth/login" && request.method() === "POST") {
      await json(route, 200, {
        user: { id: "user-a", email: "owner@example.test", display_name: "Owner" },
        workspace,
        role: "owner",
        acl_roles: ["public", "eng"],
      })
      return
    }
    if (path === "/v1/auth/logout") {
      await json(route, 204, null)
      return
    }
    if (path === "/v1/collections" && request.method() === "GET") {
      await json(route, 200, { items: collections, next_cursor: null })
      return
    }
    if (path === "/v1/collections" && request.method() === "POST") {
      if (options.delayedCollectionMutation) {
        await new Promise((resolve) => setTimeout(resolve, 250))
      }
      const body = JSON.parse(request.postData() ?? "{}") as { name?: string }
      const created = { ...collection, name: body.name ?? "New collection" }
      collections = [created]
      await json(route, 201, created)
      return
    }
    if (path === "/v1/acl-labels" && request.method() === "GET") {
      await json(route, 200, { items: [{ name: "public" }, { name: "eng" }] })
      return
    }
    if (path === "/v1/documents" && request.method() === "GET") {
      await json(route, 200, { items: documents, next_cursor: null })
      return
    }
    if (path === "/v1/documents" && request.method() === "POST") {
      documents = [document]
      await json(route, 202, {
        id: document.id,
        status: "ready",
        deduplicated: false,
      })
      return
    }
    if (path === "/v1/search" && request.method() === "POST") {
      await json(route, 200, {
        results: [
          {
            chunk_id: "chunk-a",
            document_id: document.id,
            collection_id: collection.id,
            document_title: document.title,
            chunk_index: 0,
            page_start: null,
            page_end: null,
            content: "Synthetic retrieval citation content.",
            allowed_roles: ["public"],
            citation: "document:document-a#chunk:0",
            final_score: 0.91,
            vector_score: 0.91,
            keyword_score: 0.8,
            rrf_score: 0.03,
            rerank_score: null,
          },
        ],
        rerank_applied: false,
      })
      return
    }
    if (path === "/v1/api-keys" && request.method() === "GET") {
      await json(route, 200, { items: keys, next_cursor: null })
      return
    }
    if (path === "/v1/api-keys" && request.method() === "POST") {
      const created = {
        id: "key-a",
        name: "Synthetic integration",
        prefix: "synthetic",
        scopes: ["read"],
        acl_roles: ["public"],
        expires_at: null,
        revoked_at: null,
        created_at: "2026-12-29T00:00:00Z",
        secret: "one-time-demo-key",
      }
      keys = [created]
      await json(route, 201, created)
      return
    }
    if (path === "/v1/mcp/info" && request.method() === "GET") {
      await json(route, 200, {
        endpoint: "https://synthetic.example.test/mcp",
        stdio_command: "uv run python -m talipot.mcp.stdio",
        url_env: "TALIPOT_MCP_URL",
        api_key_env: "TALIPOT_MCP_API_KEY",
      })
      return
    }
    if (path === "/v1/invitations/demo-token" && request.method() === "GET") {
      await json(route, 200, {
        email: "invitee@example.test",
        role: "viewer",
        acl_roles: ["public"],
        workspace,
        expires_at: "2027-01-10T00:00:00Z",
      })
      return
    }
    if (path === "/v1/invitations/demo-token/accept" && request.method() === "POST") {
      await json(route, 200, {
        user: { id: "invitee", email: "invitee@example.test", display_name: "Invitee" },
        workspace,
        role: "viewer",
        acl_roles: ["public"],
      })
      return
    }
    await json(route, 404, { error: { code: "not_found", message: "Not found." } })
  })
}

export async function expectNoSensitiveBrowserStorage(page: Page): Promise<void> {
  const storage = await page.evaluate(() => ({
    local: { ...localStorage },
    session: { ...sessionStorage },
  }))
  expect(JSON.stringify(Object.values(storage.local))).not.toMatch(
    /csrf|tlpt_|api[_-]?key|session/i,
  )
  expect(JSON.stringify(Object.values(storage.session))).not.toMatch(
    /csrf|tlpt_|api[_-]?key|session/i,
  )
}
