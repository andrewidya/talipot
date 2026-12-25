import {
  Database,
  FileClock,
  FileText,
  KeyRound,
  LayoutDashboard,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Users,
} from "lucide-react"
import { NavLink } from "react-router"

import { Button } from "@/components/ui/button"
import { useGetSession } from "@/api/generated"
import { cn } from "@/lib/utils"

type SidebarProps = {
  collapsed: boolean
  onToggle: () => void
}

const navigation = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/members", label: "Members", icon: Users, end: false },
  { to: "/collections", label: "Collections", icon: Database, end: false },
  { to: "/documents", label: "Documents", icon: FileText, end: false },
  { to: "/playground", label: "Retrieval", icon: Search, end: false },
  { to: "/api-keys", label: "API Keys", icon: KeyRound, end: false },
  { to: "/mcp", label: "MCP Connections", icon: Network, end: false },
  { to: "/audit", label: "Audit Log", icon: FileClock, end: false },
  { to: "/settings", label: "Settings", icon: Settings, end: false },
]

export function Sidebar({ collapsed, onToggle }: SidebarProps) {
  const session = useGetSession()
  const role =
    session.data?.data && "role" in session.data.data ? session.data.data.role : undefined
  const visibleNavigation =
    role === undefined || role === "owner" || role === "admin"
      ? navigation
      : navigation.filter((item) => item.to !== "/audit")

  return (
    <aside
      className={cn(
        "hidden min-h-screen shrink-0 border-r border-sidebar-border bg-sidebar lg:flex lg:flex-col",
        collapsed ? "w-16" : "w-60",
      )}
    >
      <div className="flex h-14 items-center justify-between border-b border-sidebar-border px-3">
        {!collapsed && (
          <span className="font-semibold tracking-tight text-sidebar-foreground">Talipot RAG</span>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          className={cn("text-sidebar-foreground", collapsed && "mx-auto")}
          onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
        </Button>
      </div>
      <nav className="flex-1 space-y-1 p-3" aria-label="Primary navigation">
        {visibleNavigation.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              cn(
                "flex h-9 items-center gap-3 rounded-md px-2.5 text-sm text-sidebar-foreground transition-colors",
                "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                collapsed && "justify-center px-0",
              )
            }
          >
            <Icon className="size-4 shrink-0" />
            {!collapsed && <span>{label}</span>}
          </NavLink>
        ))}
      </nav>
      {!collapsed && (
        <div className="border-t border-sidebar-border p-3 text-xs text-muted-foreground">
          Foundation phase
        </div>
      )}
    </aside>
  )
}
