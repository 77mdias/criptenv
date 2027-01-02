import { useCallback } from "react"
import { useTranslations } from "next-intl"

const ROLE_KEYS = ["owner", "admin", "developer", "viewer"] as const

/** A project role in the reader's language; a role this build does not know shows as is. */
export function useRoleLabel() {
  const t = useTranslations("members.roles")
  return useCallback(
    (role: string) => {
      const key = ROLE_KEYS.find((item) => item === role)
      return key ? t(key) : role
    },
    [t]
  )
}
