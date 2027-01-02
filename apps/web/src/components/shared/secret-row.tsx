"use client"

import { useLocale, useTranslations } from "next-intl"
import { Clipboard, Eye, EyeOff, History, KeyRound, Pencil, Trash2, RotateCcw, Clock, Unlink } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { useReveal } from "@/hooks/use-reveal"
import { cn, formatRelativeTime } from "@/lib/utils"
import type { SecretKind, VaultBlob } from "@/lib/api"
import { ExpirationBadge } from "./expiration-badge"

export interface DecryptedSecret {
  key: string
  value: string
  kind?: SecretKind
  /** How the environment stores this value now; absent on inherited and on new ones. */
  sealed?: Pick<VaultBlob, "iv" | "ciphertext" | "auth_tag" | "checksum">
  updatedAt?: string | null
  expiresAt?: string | null
  daysUntilExpiration?: number | null
  isExpired?: boolean
  /** Child environments: the environment this value is inherited from (null/undefined: the environment's own). */
  inheritedFrom?: string | null
}

interface SecretRowProps {
  secret: DecryptedSecret
  environmentName: string
  canManageSecrets?: boolean
  /** Records the access; the value is shown only if it resolves true. */
  onReveal: (secret: DecryptedSecret) => Promise<boolean>
  onCopy: (secret: DecryptedSecret) => void
  onEdit: (secret: DecryptedSecret) => void
  onDelete: (secret: DecryptedSecret) => void
  onRotate?: (secret: DecryptedSecret) => void
  selectable?: boolean
  selected?: boolean
  onSelectChange?: (secret: DecryptedSecret, selected: boolean) => void
  onSetExpiration?: (secret: DecryptedSecret) => void
  onOpenDetails?: (secret: DecryptedSecret) => void
}

export function SecretRow({
  secret,
  environmentName,
  canManageSecrets = true,
  onReveal,
  onCopy,
  onEdit,
  onDelete,
  onRotate,
  selectable = false,
  selected = false,
  onSelectChange,
  onSetExpiration,
  onOpenDetails,
}: SecretRowProps) {
  const { revealed, pending, toggle } = useReveal(() => onReveal(secret))
  const t = useTranslations("secrets.row")
  const tKinds = useTranslations("secrets.kinds")
  const locale = useLocale()
  const masked = "••••••••••••••••"

  // An inherited value belongs to the parent: here it can be overridden (edit) or hidden (unset), nothing else.
  const inherited = Boolean(secret.inheritedFrom)
  const showSelection = Boolean(canManageSecrets && selectable && onSelectChange)

  return (
    <div
      className={cn(
        "grid grid-cols-1 gap-3 px-4 py-4 transition-colors hover:bg-[var(--background-subtle)] md:items-center md:px-6",
        showSelection
          ? "md:grid-cols-[32px_40px_1.2fr_1.8fr_auto]"
          : "md:grid-cols-[40px_1.2fr_1.8fr_auto]"
      )}
    >
      {showSelection && (
        <div className="flex items-center md:justify-center">
          {!inherited && <input
            type="checkbox"
            aria-label={t("select", { key: secret.key })}
            checked={selected}
            onChange={(event) => onSelectChange?.(secret, event.target.checked)}
            className="h-4 w-4 rounded border-[var(--border)] bg-[var(--surface)] accent-[var(--text-primary)]"
          />}
        </div>
      )}

      <div className="hidden h-10 w-10 items-center justify-center rounded-full bg-[var(--background-muted)] text-[var(--text-tertiary)] md:flex">
        <KeyRound className="h-4 w-4" />
      </div>

      <div className="min-w-0">
        {onOpenDetails ? (
          <button
            type="button"
            aria-label={t("openDetails", { key: secret.key })}
            onClick={() => onOpenDetails(secret)}
            className="block max-w-full truncate rounded font-mono text-sm font-semibold text-[var(--text-primary)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
          >
            {secret.key}
          </button>
        ) : (
          <p className="truncate font-mono text-sm font-semibold text-[var(--text-primary)]">
            {secret.key}
          </p>
        )}
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="px-2 py-0 text-[10px]">
            {inherited ? t("inheritedFrom", { env: secret.inheritedFrom ?? "" }) : environmentName}
          </Badge>
          <Badge variant="outline" className="px-2 py-0 text-[10px]">
            {tKinds(secret.kind ?? "config")}
          </Badge>
          {secret.updatedAt && (
            <span className="font-mono text-xs text-[var(--text-muted)]">
              {formatRelativeTime(secret.updatedAt, locale)}
            </span>
          )}
          {/* M3.5.7: Expiration badge */}
          {(secret.daysUntilExpiration != null || secret.isExpired) && (
            <ExpirationBadge
              daysUntilExpiration={secret.daysUntilExpiration}
              isExpired={secret.isExpired}
              expiresAt={secret.expiresAt ?? undefined}
            />
          )}
        </div>
      </div>

      <div className="min-w-0 rounded-lg border border-[var(--border)] bg-[var(--background-subtle)] px-3 py-2">
        <p className="truncate font-mono text-xs text-[var(--text-secondary)]">
          {revealed ? secret.value : masked}
        </p>
      </div>

      <div className="flex items-center justify-end gap-1">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          aria-label={revealed ? t("hide") : t("reveal")}
          disabled={pending}
          onClick={() => void toggle()}
        >
          {revealed ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          aria-label={t("copy")}
          onClick={() => onCopy(secret)}
        >
          <Clipboard className="h-3.5 w-3.5" />
        </Button>
        {onOpenDetails && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            aria-label={t("history", { key: secret.key })}
            title={t("history", { key: secret.key })}
            onClick={() => onOpenDetails(secret)}
          >
            <History className="h-3.5 w-3.5" />
          </Button>
        )}
        {canManageSecrets && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            aria-label={inherited ? t("override") : t("edit")}
            title={inherited ? t("override") : undefined}
            onClick={() => onEdit(secret)}
          >
            <Pencil className="h-3.5 w-3.5" />
          </Button>
        )}
        {canManageSecrets && onRotate && !inherited && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            aria-label={t("rotate")}
            onClick={() => onRotate(secret)}
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
        )}
        {canManageSecrets && onSetExpiration && !inherited && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            aria-label={t("setExpiration")}
            onClick={() => onSetExpiration(secret)}
          >
            <Clock className="h-3.5 w-3.5" />
          </Button>
        )}
        {canManageSecrets && (
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 text-red-600"
            aria-label={inherited ? t("unset") : t("remove")}
            title={inherited ? t("unset") : undefined}
            onClick={() => onDelete(secret)}
          >
            {inherited ? <Unlink className="h-3.5 w-3.5" /> : <Trash2 className="h-3.5 w-3.5" />}
          </Button>
        )}
      </div>
    </div>
  )
}
