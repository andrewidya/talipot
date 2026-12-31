import axios, { type AxiosError } from "axios"
import { queryClient } from "@/lib/query-client"

export function validateApiBaseUrl(
  baseUrl: string | undefined,
  trustedOrigins: string | undefined,
  production: boolean,
): string {
  if (!baseUrl) {
    if (production) {
      throw new Error("VITE_API_BASE_URL is required in production")
    }
    return "http://localhost:8000"
  }

  if (!production) return baseUrl

  const parsed = new URL(baseUrl)
  if (parsed.protocol !== "https:") {
    throw new Error("VITE_API_BASE_URL must use HTTPS in production")
  }
  const allowedOrigins = (trustedOrigins ?? "")
    .split(",")
    .map((origin) => origin.trim())
    .filter(Boolean)
  if (!allowedOrigins.includes(parsed.origin)) {
    throw new Error("VITE_API_BASE_URL is not a trusted production origin")
  }
  return baseUrl
}

export function shouldHandleSessionExpiry(
  method: string | undefined,
  url: string,
  status: number | undefined,
): boolean {
  if (status !== 401) return false
  const path = new URL(url, "http://localhost").pathname
  const normalizedMethod = method?.toLowerCase()
  if (path === "/v1/auth/login") return false
  if (normalizedMethod === "get" && /^\/v1\/invitations\/[^/]+$/.test(path)) {
    return false
  }
  if (normalizedMethod === "post" && /^\/v1\/invitations\/[^/]+\/accept$/.test(path)) {
    return false
  }
  if (normalizedMethod === "post" && path === "/v1/password-reset/confirm") {
    return false
  }
  return true
}

const apiClient = axios.create({
  baseURL: validateApiBaseUrl(
    import.meta.env.VITE_API_BASE_URL,
    import.meta.env.VITE_API_TRUSTED_ORIGINS,
    import.meta.env.PROD,
  ),
  withCredentials: true,
  headers: { Accept: "application/json" },
})

export const SESSION_EXPIRED_EVENT = "rag-session-expired"

let csrfToken: string | null = null

export function setCsrfToken(token: string): void {
  csrfToken = token
}

export function clearCsrfToken(): void {
  csrfToken = null
}

export function clearSessionState(): void {
  clearCsrfToken()
  queryClient.clear()
}

apiClient.interceptors.request.use((config) => {
  const method = config.method?.toLowerCase()
  if (csrfToken && method && ["post", "put", "patch", "delete"].includes(method)) {
    config.headers.set("X-CSRF-Token", csrfToken)
  }
  return config
})

apiClient.interceptors.response.use(undefined, (error: AxiosError) => {
  const url = error.config?.url ?? ""
  if (shouldHandleSessionExpiry(error.config?.method, url, error.response?.status)) {
    clearSessionState()
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
  }
  return Promise.reject(error)
})

export const customInstance = <T>(url: string, options?: RequestInit): Promise<T> => {
  const headers = options?.headers
    ? Object.fromEntries(new Headers(options.headers).entries())
    : undefined
  return apiClient
    .request<T>({
      url,
      method: options?.method,
      headers,
      data: options?.body,
      signal: options?.signal ?? undefined,
    })
    .then(
      ({ data, status, headers }) =>
        ({
          data,
          status,
          headers: new Headers(headers as Record<string, string>),
        }) as T,
    )
}

export type ErrorType<Error> = AxiosError<Error>
export type BodyType<BodyData> = BodyData
