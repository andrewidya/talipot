import {
  UpdateMemberRequestRole as RoleValues,
  type Role,
  type UpdateMemberRequestRole,
} from "@/api/generated"

export function rolesForPrincipal(currentRole?: Role): UpdateMemberRequestRole[] {
  return Object.values(RoleValues).filter(
    (value) => currentRole !== "admin" || value === "editor" || value === "viewer",
  )
}

export function canEditMemberRole(currentRole?: Role, memberRole?: Role): boolean {
  return memberRole !== "owner" && !(currentRole === "admin" && memberRole === "admin")
}
