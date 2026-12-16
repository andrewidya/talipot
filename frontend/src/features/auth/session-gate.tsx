import { useEffect, type PropsWithChildren } from "react"
import { Navigate, useLocation, useNavigate } from "react-router"

import { useGetCsrfToken, useGetSession } from "@/api/generated"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Skeleton } from "@/components/ui/skeleton"
import { clearCsrfToken, SESSION_EXPIRED_EVENT, setCsrfToken } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"

export function SessionGate({ children }: PropsWithChildren) {
  const location = useLocation()
  const navigate = useNavigate()
  const session = useGetSession({ query: { retry: false } })
  const csrf = useGetCsrfToken({ query: { enabled: session.isSuccess, retry: false } })

  useEffect(() => {
    clearCsrfToken()
    const handleExpired = () => {
      clearCsrfToken()
      queryClient.clear()
      navigate("/login", { replace: true })
    }
    window.addEventListener(SESSION_EXPIRED_EVENT, handleExpired)
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, handleExpired)
  }, [navigate])

  useEffect(() => {
    const payload = csrf.data?.data
    if (payload && "csrf_token" in payload && typeof payload.csrf_token === "string") {
      setCsrfToken(payload.csrf_token)
    }
  }, [csrf.data])

  if (session.isPending || (session.isSuccess && (csrf.isPending || csrf.isFetching))) {
    return (
      <div className="min-h-screen bg-background p-6">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="mt-6 h-64 w-full" />
      </div>
    )
  }

  if (session.isError) {
    const status = session.error.response?.status
    if (status === 401) {
      clearCsrfToken()
      return <Navigate to="/login" replace state={{ from: location.pathname }} />
    }
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <Alert variant="destructive" className="max-w-lg">
          <AlertTitle>Workspace unavailable</AlertTitle>
          <AlertDescription>We could not load your session. Try again later.</AlertDescription>
        </Alert>
      </div>
    )
  }

  if (csrf.isError) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <Alert variant="destructive" className="max-w-lg">
          <AlertTitle>Security token unavailable</AlertTitle>
          <AlertDescription>Reload the page to request a new CSRF token.</AlertDescription>
        </Alert>
      </div>
    )
  }

  return <>{children}</>
}
