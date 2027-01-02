"use client"

import { useState } from "react"
import { useTranslations } from "next-intl"
import { AlertTriangle, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { SecondFactorField, useSecondFactor } from "@/components/shared/second-factor"
import { Link } from "@/i18n/navigation"
import { authApi } from "@/lib/api"
import { projectsBlockingDeletion } from "@/lib/api/client"
import { RowIcon, SectionHeader } from "./account-ui"

interface DeleteAccountCardProps {
  onDeleted: () => void
  onError: (message: string) => void
}

/** Deletes the account once the confirmation word is typed. Projects with other members have to go first. */
export function DeleteAccountCard({ onDeleted, onError }: DeleteAccountCardProps) {
  const t = useTranslations("account")
  const [confirming, setConfirming] = useState(false)
  const [typed, setTyped] = useState("")
  const [deleting, setDeleting] = useState(false)
  const factor = useSecondFactor()
  const [blocking, setBlocking] = useState<{ id: string; name: string }[]>([])

  const remove = async () => {
    if (!factor.ready || deleting) return
    if (typed !== t("dangerZone.confirmWord")) {
      onError(t("messages.deleteConfirmationWord", { word: t("dangerZone.confirmWord") }))
      return
    }
    setDeleting(true)
    setBlocking([])
    try {
      if (await factor.run(async (code) => void (await authApi.deleteAccount(code)))) onDeleted()
    } catch (err) {
      const projects = projectsBlockingDeletion(err)
      if (projects.length > 0) setBlocking(projects)
      else onError(err instanceof Error ? err.message : t("messages.deleteError"))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <Card className="border-red-500/30 bg-red-500/5">
      <SectionHeader
        icon={AlertTriangle}
        tone="danger"
        title={t("dangerZone.title")}
        description={t("dangerZone.description")}
      />

      {confirming ? (
        <div className="space-y-3 rounded-xl border border-red-500/30 bg-[var(--surface)] p-4">
          <p className="text-sm text-[var(--text-tertiary)] font-mono">
            {t.rich("dangerZone.deleteWarning", {
              word: t("dangerZone.confirmWord"),
              strong: (chunks) => <span className="font-bold text-red-500">{chunks}</span>,
            })}
          </p>
          <Input
            aria-label={t("messages.deleteConfirmationWord", { word: t("dangerZone.confirmWord") })}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={t("dangerZone.confirmWord")}
            className="font-mono"
          />
          <SecondFactorField factor={factor} disabled={deleting} onEnter={() => void remove()} />
          {blocking.length > 0 && (
            <div role="alert" className="space-y-2 text-sm text-[var(--text-primary)]">
              <p>{t("dangerZone.sharedProjects")}</p>
              <ul className="list-disc space-y-1 pl-5">
                {blocking.map((project) => (
                  <li key={project.id}>
                    <Link href={`/projects/${project.id}/members`} className="break-all underline underline-offset-2">
                      {project.name}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="danger" loading={deleting} disabled={!factor.ready} onClick={() => void remove()}>
              <Trash2 className="h-4 w-4 mr-1" /> {t("dangerZone.deletePermanently")}
            </Button>
            <Button size="sm" variant="secondary" disabled={deleting} onClick={() => setConfirming(false)}>
              {t("dangerZone.cancel")}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-xl border border-red-500/20 bg-[var(--surface)] p-4">
          <div className="flex items-center gap-3 min-w-0">
            <RowIcon icon={Trash2} tone="danger" />
            <div className="min-w-0">
              <p className="text-sm font-medium text-[var(--text-primary)]">{t("dangerZone.deleteAccount")}</p>
              <p className="text-xs text-[var(--text-muted)] font-mono">
                {t("dangerZone.deleteAccountDescription")}
              </p>
            </div>
          </div>
          <Button size="sm" variant="danger" className="shrink-0 self-start sm:self-auto" onClick={() => setConfirming(true)}>
            <Trash2 className="h-4 w-4 mr-1" /> {t("dangerZone.deleteAccount")}
          </Button>
        </div>
      )}
    </Card>
  )
}
