"use client"

import { useId } from "react"
import { useTranslations } from "next-intl"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"

export const DEFAULT_EXPIRY_DAYS = "90"
const MAX_DAYS = 365

/** Days as typed; null: the person chose that it never expires. */
export type Expiry = string | null

/** The number to send, undefined for "never", or null while what was typed is not a valid term. */
export function expiryDays(expiry: Expiry): number | undefined | null {
  if (expiry === null) return undefined
  const days = Number(expiry)
  return Number.isInteger(days) && days >= 1 && days <= MAX_DAYS ? days : null
}

/** How long a token or key lives: 90 days unless the person picks another term, or none on purpose. */
export function ExpiryField({ value, onChange }: { value: Expiry; onChange: (value: Expiry) => void }) {
  const t = useTranslations("settings.expiry")
  const id = useId()
  return (
    <div className="space-y-2">
      <Input
        id={id}
        label={t("label")}
        type="number"
        min={1}
        max={MAX_DAYS}
        value={value ?? ""}
        disabled={value === null}
        onChange={(event) => onChange(event.target.value)}
        error={expiryDays(value) === null ? t("invalid", { max: MAX_DAYS }) : undefined}
      />
      <Checkbox checked={value === null} onChange={(event) => onChange(event.target.checked ? null : DEFAULT_EXPIRY_DAYS)}>
        {t("never")}
      </Checkbox>
      {value === null && <p role="status" className="text-xs text-[var(--text-secondary)]">{t("neverWarning")}</p>}
    </div>
  )
}
