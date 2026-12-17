import { describe, expect, it } from "vitest"

import { queryClient } from "./query-client"
import { clearSessionState, shouldHandleSessionExpiry, validateApiBaseUrl } from "./api-client"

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
    expect(shouldHandleSessionExpiry("delete", "/v1/invitations/id", 401)).toBe(true)
    expect(shouldHandleSessionExpiry("patch", "/v1/members/id", 401)).toBe(true)
  })

  it("clears the cache when the authenticated identity changes", () => {
    queryClient.setQueryData(["/v1/members"], { tenant: "old" })
    clearSessionState()
    expect(queryClient.getQueryData(["/v1/members"])).toBeUndefined()
  })
})
