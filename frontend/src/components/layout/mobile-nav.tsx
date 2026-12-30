import {
  Database,
  FileClock,
  FileText,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  Users,
} from "lucide-react"
import { NavLink } from "react-router"

import { Button } from "@/components/ui/button"
import { useGetSession } from "@/api/generated"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"
import { cn } from "@/lib/utils"

export function MobileNav() {
  const session = useGetSession()
  const role =
    session.data?.data && "role" in session.data.data ? session.data.data.role : undefined
  const canViewAudit = role === undefined || role === "owner" || role === "admin"

  return (
    <Sheet>
      <SheetTrigger
        render={
          <Button variant="ghost" size="icon" aria-label="Open navigation">
            <Menu />
          </Button>
        }
      />
      <SheetContent side="left" className="w-72 bg-sidebar p-0">
        <SheetHeader className="border-b border-sidebar-border px-5 py-4 text-left">
          <SheetTitle className="text-sidebar-foreground">Talipot RAG</SheetTitle>
        </SheetHeader>
        <nav className="space-y-1 p-4" aria-label="Mobile navigation">
          <SheetClose
            render={
              <NavLink
                to="/"
                end
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <LayoutDashboard className="size-4" /> Dashboard
          </SheetClose>
          {canViewAudit && (
            <SheetClose
              render={
                <NavLink
                  to="/audit"
                  className={({ isActive }) =>
                    cn(
                      "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                      "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                      isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                    )
                  }
                />
              }
            >
              <FileClock className="size-4" /> Audit Log
            </SheetClose>
          )}
          <SheetClose
            render={
              <NavLink
                to="/settings"
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <Settings className="size-4" /> Settings
          </SheetClose>
          <SheetClose
            render={
              <NavLink
                to="/playground"
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <Search className="size-4" /> Retrieval
          </SheetClose>
          <SheetClose
            render={
              <NavLink
                to="/collections"
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <Database className="size-4" /> Collections
          </SheetClose>
          <SheetClose
            render={
              <NavLink
                to="/documents"
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <FileText className="size-4" /> Documents
          </SheetClose>
          <SheetClose
            render={
              <NavLink
                to="/members"
                className={({ isActive }) =>
                  cn(
                    "flex h-10 items-center gap-3 rounded-md px-3 text-sm text-sidebar-foreground",
                    "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                  )
                }
              />
            }
          >
            <Users className="size-4" /> Members
          </SheetClose>
        </nav>
      </SheetContent>
    </Sheet>
  )
}
