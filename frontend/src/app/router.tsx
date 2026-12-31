import { Navigate, Route, Routes } from "react-router"

import { SessionGate } from "@/features/auth/session-gate"
import { AppShell } from "@/components/layout/app-shell"
import { LoginPage } from "@/features/auth/login-page"
import { AccountSecurityPage } from "@/features/auth/account-security-page"
import { ResetPasswordPage } from "@/features/auth/reset-password-page"
import { AcceptInvitationPage } from "@/features/auth/accept-invitation-page"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { DesignPage } from "@/features/design/design-page"
import { MembersPage } from "@/features/members/members-page"
import { CollectionsPage } from "@/features/collections/collections-page"
import { DocumentsPage } from "@/features/documents/documents-page"
import { PlaygroundPage } from "@/features/playground/playground-page"
import { ApiKeysPage } from "@/features/api-keys/api-keys-page"
import { McpConnectionsPage } from "@/features/mcp/mcp-connections-page"
import { AuditPage } from "@/features/audit/audit-page"
import { SettingsPage } from "@/features/settings/settings-page"

export function AppRouter() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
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
      <Route
        path="/collections"
        element={
          <SessionGate>
            <AppShell>
              <CollectionsPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/documents"
        element={
          <SessionGate>
            <AppShell>
              <DocumentsPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/playground"
        element={
          <SessionGate>
            <AppShell>
              <PlaygroundPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/api-keys"
        element={
          <SessionGate>
            <AppShell>
              <ApiKeysPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/mcp"
        element={
          <SessionGate>
            <AppShell>
              <McpConnectionsPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/audit"
        element={
          <SessionGate>
            <AppShell>
              <AuditPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/settings"
        element={
          <SessionGate>
            <AppShell>
              <SettingsPage />
            </AppShell>
          </SessionGate>
        }
      />
      <Route
        path="/settings/security"
        element={
          <SessionGate>
            <AppShell>
              <AccountSecurityPage />
            </AppShell>
          </SessionGate>
        }
      />
      {import.meta.env.DEV && <Route path="/_design" element={<DesignPage />} />}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
