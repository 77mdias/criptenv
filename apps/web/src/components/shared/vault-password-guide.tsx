"use client"

import { useTranslations } from "next-intl"
import { AlertTriangle } from "lucide-react"
import { passwordStrength } from "@/lib/security/password-strength"
import { cn } from "@/lib/utils"

// Spelled out so scripts/audit-i18n-keys.mjs resolves `levels.${...}`.
const LEVELS = ["weak", "fair", "good", "strong"] as const
const TONES = { weak: "bg-red-500", fair: "bg-amber-500", good: "bg-lime-500", strong: "bg-green-500" } as const

/** How strong the typed password looks. Advice only: nothing is refused here. */
export function PasswordStrengthMeter({ password }: { password: string }) {
  const t = useTranslations("common.passwordStrength")
  if (!password) return null
  const level = passwordStrength(password)
  return (
    <div className="space-y-1">
      <div className="grid grid-cols-4 gap-1" aria-hidden>
        {LEVELS.map((item, index) => (
          <span
            key={item}
            className={cn("h-1 rounded-full", index <= LEVELS.indexOf(level) ? TONES[level] : "bg-[var(--background-muted)]")}
          />
        ))}
      </div>
      <p aria-live="polite" className="text-xs text-[var(--text-secondary)]">
        {t("label", { level: t(`levels.${level}`) })}
      </p>
    </div>
  )
}

/** Losing the vault password loses the secrets: said before the password is set, not after. */
export function VaultPasswordLossWarning() {
  const tVault = useTranslations("common.vaultPassword")
  return (
    <div className="flex items-start gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" aria-hidden />
      <div className="text-sm">
        <p className="font-semibold text-[var(--text-primary)]">{tVault("lossTitle")}</p>
        <p className="mt-0.5 text-[var(--text-secondary)]">{tVault("lossBody")}</p>
      </div>
    </div>
  )
}
