import axios, { type AxiosError } from "axios"

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000",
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

apiClient.interceptors.request.use((config) => {
  const method = config.method?.toLowerCase()
  if (csrfToken && method && ["post", "put", "patch", "delete"].includes(method)) {
    config.headers.set("X-CSRF-Token", csrfToken)
  }
  return config
})

apiClient.interceptors.response.use(undefined, (error: AxiosError) => {
  const url = error.config?.url ?? ""
  if (
    error.response?.status === 401 &&
    !url.includes("/v1/auth/login") &&
    !url.includes("/v1/invitations/")
  ) {
    clearCsrfToken()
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
