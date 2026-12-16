import { Navigate, Route, Routes } from "react-router"

import { SessionGate } from "@/features/auth/session-gate"
import { AppShell } from "@/components/layout/app-shell"
import { LoginPage } from "@/features/auth/login-page"
import { AcceptInvitationPage } from "@/features/auth/accept-invitation-page"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { DesignPage } from "@/features/design/design-page"
import { MembersPage } from "@/features/members/members-page"

export function AppRouter() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/invitations/:token" element={<AcceptInvitationPage />} />
      <Route
        path="/"
        element={
          <SessionGate>
            <AppShell>
              <DashboardPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/members"
        element={
          <SessionGate>
            <AppShell>
              <MembersPage />
            </AppShell>
          </SessionGate>
        }
      />
      {import.meta.env.DEV && <Route path="/_design" element={<DesignPage />} />}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
