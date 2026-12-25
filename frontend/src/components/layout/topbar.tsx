import { LogOut, Moon, Sun, UserCircle } from "lucide-react"
import { useEffect, useState } from "react"
import { useNavigate } from "react-router"

import { useGetSession, useLogout, type WorkspaceSummary } from "@/api/generated"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { MobileNav } from "@/components/layout/mobile-nav"
import { clearCsrfToken } from "@/lib/api-client"
import { queryClient } from "@/lib/query-client"

function WorkspaceContext({ workspace }: { workspace?: WorkspaceSummary }) {
  return (
    <div className="hidden text-sm text-muted-foreground sm:block">
      Workspace <span className="mx-1 text-border">/</span>{" "}
      <span className="font-medium text-foreground">{workspace?.name ?? "Talipot RAG"}</span>
      {workspace?.slug && (
        <Badge variant="outline" className="ml-2 font-mono text-[10px]">
          {workspace.slug}
        </Badge>
      )}
    </div>
  )
}

function ThemeToggle({ dark, onToggle }: { dark: boolean; onToggle: () => void }) {
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={dark ? "Use light theme" : "Use dark theme"}
      onClick={onToggle}
    >
      {dark ? <Sun /> : <Moon />}
    </Button>
  )
}

type AccountMenuProps = {
  email?: string
  isLoggingOut: boolean
  onLogout: () => void
}

function AccountMenu({ email, isLoggingOut, onLogout }: AccountMenuProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            className="aria-expanded:bg-accent aria-expanded:text-accent-foreground"
            aria-label="Account menu"
          />
        }
      >
        <UserCircle />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>{email ?? "Workspace account"}</DropdownMenuLabel>
        <DropdownMenuItem disabled={isLoggingOut} onClick={onLogout}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function Topbar() {
  const navigate = useNavigate()
  const session = useGetSession()
  const logout = useLogout()
  const [dark, setDark] = useState(() => localStorage.getItem("rag-theme") === "dark")
  const sessionData = session.data?.data
  const workspace = sessionData && "workspace" in sessionData ? sessionData.workspace : undefined
  const user = sessionData && "user" in sessionData ? sessionData.user : undefined

  const handleLogout = () => {
    logout.mutate(undefined, {
      onSuccess: () => {
        clearCsrfToken()
        queryClient.clear()
        navigate("/login", { replace: true })
      },
    })
  }

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
    localStorage.setItem("rag-theme", dark ? "dark" : "light")
  }, [dark])

  return (
    <header className="flex h-14 items-center justify-between border-b border-border bg-background px-4 lg:px-6">
      <div className="flex items-center gap-3">
        <div className="lg:hidden">
          <MobileNav />
        </div>
        <WorkspaceContext workspace={workspace} />
      </div>
      <div className="flex items-center gap-2">
        <span className="hidden text-sm text-muted-foreground md:block">{user?.display_name}</span>
        <ThemeToggle dark={dark} onToggle={() => setDark((value) => !value)} />
        <AccountMenu email={user?.email} isLoggingOut={logout.isPending} onLogout={handleLogout} />
      </div>
    </header>
  )
}
