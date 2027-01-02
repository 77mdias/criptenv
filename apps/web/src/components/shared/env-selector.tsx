"use client"

import { AlertTriangle, Lock } from "lucide-react"
import { useTranslations } from "next-intl"

import type { Environment } from "@/lib/api"
import { useEnvironmentLabel } from "@/lib/projects/environment-label"
import { isProductionEnvironment } from "@/lib/projects/environments"
import { cn } from "@/lib/utils"

interface EnvSelectorProps {
  environments: Environment[]
  activeEnvironmentId: string | null
  secretCounts?: Record<string, number>
  onSelect: (environment: Environment) => void
}

export function EnvSelector({
  environments,
  activeEnvironmentId,
  secretCounts = {},
  onSelect,
}: EnvSelectorProps) {
  const t = useTranslations("settings.environments")
  const tProduction = useTranslations("secrets.production")
  const environmentLabel = useEnvironmentLabel()
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-[var(--border)]" role="tablist">
      {environments.map((environment) => {
        const active = environment.id === activeEnvironmentId
        const label = environmentLabel(environment)
        const production = isProductionEnvironment(environment)

        return (
          <button
            key={environment.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onSelect(environment)}
            className={cn(
              "min-h-10 shrink-0 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors",
              active && production
                ? "border-red-500 bg-red-500/10 text-red-600 dark:text-red-400"
                : active
                ? "border-[var(--accent)] text-[var(--text-primary)]"
                : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            )}
          >
            {environment.restricted && (
              <Lock className="mr-1.5 inline h-3.5 w-3.5 align-[-2px]" aria-label={t("restricted")} />
            )}
            {production && (
              <AlertTriangle className="mr-1.5 inline h-3.5 w-3.5 align-[-2px] text-red-500" aria-label={tProduction("badge")} />
            )}
            {label}
            <span className="ml-2 font-mono text-xs text-[var(--text-muted)]">
              {secretCounts[environment.id] ?? environment.secrets_count ?? 0}
            </span>
          </button>
        )
      })}
    </div>
  )
}
