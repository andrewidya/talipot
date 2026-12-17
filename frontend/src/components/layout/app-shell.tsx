import type { PropsWithChildren } from "react"
import { useState } from "react"

import { Sidebar } from "@/components/layout/sidebar"
import { Topbar } from "@/components/layout/topbar"

const COLLAPSED_KEY = "rag-sidebar-collapsed"

export function AppShell({ children }: PropsWithChildren) {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED_KEY) === "true")

  const toggle = () => {
    setCollapsed((value) => {
      const next = !value
      localStorage.setItem(COLLAPSED_KEY, String(next))
      return next
    })
  }

  return (
    <div className="flex min-h-screen bg-background">
      <a
        href="#main-content"
        className="sr-only z-50 rounded-md bg-background p-3 text-sm text-foreground focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        Skip to main content
      </a>
      <Sidebar collapsed={collapsed} onToggle={toggle} />
      <div id="main-content" className="min-w-0 flex-1">
        <Topbar />
        {children}
      </div>
    </div>
  )
}
