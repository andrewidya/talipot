export type AuditFilters = {
  actor: string
  action: string
  result: string
}

export type ActionInputChangeDetails = {
  isItemPress?: boolean
  cancel: () => void
}
