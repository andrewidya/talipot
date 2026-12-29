import type { Document, Role } from "@/api/generated"

export function canDeleteDocument(
  document: Document,
  role: Role | undefined,
  sessionAclRoles: string[],
): boolean {
  if (role === "owner" || role === "admin") return true
  return (
    role === "editor" && document.allowed_roles.every((label) => sessionAclRoles.includes(label))
  )
}
