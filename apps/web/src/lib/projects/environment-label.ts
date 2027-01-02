import { useCallback } from "react"
import { useTranslations } from "next-intl"

// Every project is created with these three; spelled out so scripts/audit-i18n-keys.mjs resolves the lookup.
const SEEDED = ["production", "staging", "development"] as const

/** An environment's name for people. A display name someone typed wins; the seeded ones are translated. */
export function useEnvironmentLabel() {
  const t = useTranslations("secrets.environmentNames")
  return useCallback(
    (environment: { name: string; display_name?: string | null } | null | undefined): string => {
      if (!environment) return ""
      const { name, display_name: displayName } = environment
      const seeded = SEEDED.find((item) => item === name)
      if (seeded && (!displayName || displayName.toLowerCase() === seeded)) return t(seeded)
      return displayName || name
    },
    [t]
  )
}
