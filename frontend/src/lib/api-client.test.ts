import { describe, expect, it, vi } from "vitest"

import { queryClient } from "./query-client"

type HeaderBag = {
  set: ReturnType<typeof vi.fn>
}

type RequestInterceptor = (config: { headers: HeaderBag; method?: string }) => {
  headers: HeaderBag
}

const axiosMocks = vi.hoisted(() => {
  let requestInterceptor: RequestInterceptor | undefined
  let lastHeaders: HeaderBag | undefined

  const request = vi.fn(async (config: { headers?: Record<string, string>; method?: string }) => {
    const headers: HeaderBag = { set: vi.fn() }
    lastHeaders = headers
    const configured = requestInterceptor?.({ ...config, headers }) ?? { headers }
    return { data: {}, status: 200, headers: {}, config: configured }
  })

  return {
    request,
    getLastHeaders: () => lastHeaders,
    setRequestInterceptor: (
      interceptor: (config: { headers: HeaderBag; method?: string }) => {
        headers: HeaderBag
      },
    ) => {
      requestInterceptor = interceptor
    },
  }
})

vi.mock("axios", () => ({
  default: {
    create: () => ({
      request: axiosMocks.request,
      interceptors: {
        request: {
          use: (interceptor: RequestInterceptor) => axiosMocks.setRequestInterceptor(interceptor),
        },
        response: { use: vi.fn() },
      },
    }),
  },
}))

const {
  clearCsrfToken,
  clearSessionState,
  customInstance,
  setCsrfToken,
  shouldHandleSessionExpiry,
  validateApiBaseUrl,
} = await import("./api-client")

describe("API client security", () => {
  it("rejects missing or untrusted production API configuration", () => {
    expect(() => validateApiBaseUrl(undefined, "https://api.example.com", true)).toThrow()
    expect(() =>
      validateApiBaseUrl("http://api.example.com", "http://api.example.com", true),
    ).toThrow()
    expect(() =>
      validateApiBaseUrl("https://api.example.com", "https://other.example.com", true),
    ).toThrow()
    expect(validateApiBaseUrl("https://api.example.com", "https://api.example.com", true)).toBe(
      "https://api.example.com",
    )
  })

  it("handles protected invitation revoke but not public invitation reads", () => {
    expect(shouldHandleSessionExpiry("get", "/v1/invitations/token", 401)).toBe(false)
    expect(shouldHandleSessionExpiry("post", "/v1/invitations/token/accept", 401)).toBe(false)
    expect(shouldHandleSessionExpiry("post", "/v1/password-reset/confirm", 401)).toBe(false)
    expect(shouldHandleSessionExpiry("delete", "/v1/invitations/id", 401)).toBe(true)
    expect(shouldHandleSessionExpiry("patch", "/v1/members/id", 401)).toBe(true)
  })

  it("clears the cache when the authenticated identity changes", () => {
    queryClient.setQueryData(["/v1/members"], { tenant: "old" })
    clearSessionState()
    expect(queryClient.getQueryData(["/v1/members"])).toBeUndefined()
  })

  it("injects the in-memory CSRF token only into unsafe requests", async () => {
    setCsrfToken("stable-token")

    await customInstance("/v1/workspace/settings", { method: "PATCH" })
    expect(axiosMocks.getLastHeaders()?.set).toHaveBeenCalledWith("X-CSRF-Token", "stable-token")

    axiosMocks.getLastHeaders()?.set.mockClear()
    await customInstance("/v1/auth/session", { method: "GET" })
    expect(axiosMocks.getLastHeaders()?.set).not.toHaveBeenCalled()

    clearCsrfToken()
  })
})
