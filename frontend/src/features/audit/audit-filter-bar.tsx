import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Card, CardContent } from "@/components/ui/card"
import { AUDIT_ACTION_OPTIONS, AUDIT_RESULT_OPTIONS } from "./audit-filter-options"
import type { ActionInputChangeDetails, AuditFilters } from "./audit-filter-types"

type AuditFilterBarProps = {
  filters: AuditFilters
  actionSearch: string
  onActorChange: (value: string) => void
  onActionChange: (value: unknown) => void
  onActionInputChange: (value: string, details: ActionInputChangeDetails) => void
  onResultChange: (value: unknown) => void
}

export function AuditFilterBar({
  filters,
  actionSearch,
  onActorChange,
  onActionChange,
  onActionInputChange,
  onResultChange,
}: AuditFilterBarProps) {
  return (
    <Card>
      <CardContent className="grid gap-3 pt-6 md:grid-cols-3">
        <Input
          aria-label="Filter actor"
          placeholder="Actor ID"
          value={filters.actor}
          onChange={(event) => onActorChange(event.target.value)}
        />
        <Combobox
          items={AUDIT_ACTION_OPTIONS}
          value={filters.action || null}
          inputValue={actionSearch}
          onValueChange={onActionChange}
          onInputValueChange={onActionInputChange}
        >
          <ComboboxInput aria-label="Filter action" placeholder="Action" showClear />
          <ComboboxContent>
            <ComboboxList>
              {(action: string) => (
                <ComboboxItem key={action} value={action}>
                  {action}
                </ComboboxItem>
              )}
            </ComboboxList>
            <ComboboxEmpty>No actions match.</ComboboxEmpty>
          </ComboboxContent>
        </Combobox>
        <Select value={filters.result || "all"} onValueChange={onResultChange}>
          <SelectTrigger aria-label="Filter result" className="w-full">
            <SelectValue placeholder="Result" />
          </SelectTrigger>
          <SelectContent>
            {AUDIT_RESULT_OPTIONS.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </CardContent>
    </Card>
  )
}
