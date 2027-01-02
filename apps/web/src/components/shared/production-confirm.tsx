"use client"

import { useTranslations } from "next-intl"
import { AlertTriangle } from "lucide-react"
import { Checkbox } from "@/components/ui/checkbox"

interface ProductionConfirmProps {
  environmentName: string
  checked: boolean
  error?: string
  /** What is about to change, when it is not the open environment (default). */
  notice?: string
  label?: string
  onChange: (checked: boolean) => void
}

/** The extra step before writing to the live environment. */
export function ProductionConfirm({ environmentName, checked, error, notice, label, onChange }: ProductionConfirmProps) {
  const t = useTranslations("secrets.production")
  return (
    <div className="space-y-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3">
      <p className="flex items-start gap-2 text-sm font-medium text-[var(--text-primary)]">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" aria-hidden />
        {notice ?? t("notice", { environment: environmentName })}
      </p>
      <Checkbox required checked={checked} error={error} onChange={(event) => onChange(event.target.checked)}>
        {label ?? t("confirm", { environment: environmentName })}
      </Checkbox>
    </div>
  )
}
