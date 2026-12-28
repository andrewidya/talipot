import { useState } from "react"
import type { ActionInputChangeDetails, AuditFilters } from "./audit-filter-types"

type AuditFilterState = {
  filters: AuditFilters
  actionSearch: string
  cursor: string | undefined
  handleActorChange: (value: string) => void
  handleActionChange: (value: unknown) => void
  handleActionInputChange: (value: string, details: ActionInputChangeDetails) => void
  handleResultChange: (value: unknown) => void
  setNextCursor: (cursor: string | null | undefined) => void
}

export function useAuditFilters(): AuditFilterState {
  const [filters, setFilters] = useState<AuditFilters>({ actor: "", action: "", result: "" })
  const [actionSearch, setActionSearch] = useState("")
  const [cursor, setCursor] = useState<string | undefined>()

  function updateFilter(name: keyof AuditFilters, value: string): void {
    setFilters((current) => ({ ...current, [name]: value }))
    setCursor(undefined)
  }

  function handleActionInputChange(value: string, details: ActionInputChangeDetails): void {
    if (details.reason === "item-press" || details.isItemPress) {
      return
    }
    setActionSearch(value)
    if (filters.action) updateFilter("action", "")
  }

  function handleActionChange(value: unknown): void {
    const selectedAction = typeof value === "string" ? value : ""
    setActionSearch(selectedAction)
    updateFilter("action", selectedAction)
  }

  function handleResultChange(value: unknown): void {
    const selectedResult = value !== "all" && typeof value === "string" ? value : ""
    updateFilter("result", selectedResult)
  }

  function handleActorChange(value: string): void {
    updateFilter("actor", value)
  }

  function setNextCursor(nextCursor: string | null | undefined): void {
    setCursor(nextCursor ?? undefined)
  }

  return {
    filters,
    actionSearch,
    cursor,
    handleActorChange,
    handleActionChange,
    handleActionInputChange,
    handleResultChange,
    setNextCursor,
  }
}
