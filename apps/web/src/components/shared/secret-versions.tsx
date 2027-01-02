"use client"

import { useEffect, useState } from "react"
import { useLocale, useTranslations } from "next-intl"
import { Eye, EyeOff } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useReveal } from "@/hooks/use-reveal"
import { rotationApi } from "@/lib/api"
import type { SecretVersion, SecretVersionList } from "@/lib/api/client"
import { formatRelativeTime } from "@/lib/utils"

interface SecretVersionsProps {
  projectId: string
  environmentId: string
  secretKey: string
  /** Bumps after a save, so the list is read again. */
  refreshKey: number
  /** The decrypted old value, or null when it was not released. Absent while the vault is locked. */
  onReveal?: (versionId: string) => Promise<string | null>
}

/** Previous values of a secret: when each was replaced and by whom. The value only shows on request. */
export function SecretVersions({ projectId, environmentId, secretKey, refreshKey, onReveal }: SecretVersionsProps) {
  const t = useTranslations("secrets.detail")
  // A result only counts for the request that produced it, so a stale one reads as "loading".
  const requestKey = `${environmentId}:${secretKey}:${refreshKey}`
  const [result, setResult] = useState<{ key: string; list?: SecretVersionList } | null>(null)
  const current = result?.key === requestKey ? result : null

  useEffect(() => {
    let cancelled = false
    rotationApi
      .listVersions(projectId, environmentId, secretKey)
      .then((list) => !cancelled && setResult({ key: requestKey, list }))
      .catch(() => !cancelled && setResult({ key: requestKey }))
    return () => {
      cancelled = true
    }
  }, [projectId, environmentId, secretKey, requestKey])

  if (!current) return <p className="text-sm text-[var(--text-tertiary)]">{t("historyLoading")}</p>
  if (!current.list) return <p className="text-sm text-red-600">{t("historyError")}</p>
  return (
    <>
      <p className="text-xs text-[var(--text-muted)]">{t("versionsNote", { keep: current.list.keep })}</p>
      {current.list.items.length === 0 ? (
        <p className="text-sm text-[var(--text-tertiary)]">{t("versionsEmpty")}</p>
      ) : (
        <ol className="space-y-2">
          {current.list.items.map((version) => (
            <VersionRow key={version.id} version={version} onReveal={onReveal} />
          ))}
        </ol>
      )}
    </>
  )
}

function VersionRow({ version, onReveal }: { version: SecretVersion; onReveal?: SecretVersionsProps["onReveal"] }) {
  const t = useTranslations("secrets.detail")
  const locale = useLocale()
  const [value, setValue] = useState<string | null>(null)
  const { revealed, pending, toggle } = useReveal(async () => {
    const released = onReveal ? await onReveal(version.id) : null
    setValue(released)
    return released !== null
  })

  return (
    <li className="rounded-lg border border-[var(--border)] p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="min-w-0 text-xs text-[var(--text-secondary)]">
          <span className="mr-2 font-mono text-sm text-[var(--text-primary)]">v{version.version}</span>
          <time dateTime={version.replaced_at} title={new Date(version.replaced_at).toLocaleString(locale)}>
            {t("versionReplaced", { when: formatRelativeTime(version.replaced_at, locale) })}
          </time>
          {version.replaced_by_name && ` ${t("rotatedBy", { name: version.replaced_by_name })}`}
        </p>
        {onReveal && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0"
            disabled={pending}
            aria-label={t(revealed ? "versionHide" : "versionReveal", { version: version.version })}
            onClick={() => void toggle()}
          >
            {revealed ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          </Button>
        )}
      </div>
      {revealed && <p className="mt-2 break-all font-mono text-xs text-[var(--text-primary)]">{value}</p>}
    </li>
  )
}
