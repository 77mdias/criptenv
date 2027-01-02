"use client"

import { useState } from "react"
import { useTranslations } from "next-intl"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { SecondFactorField, useSecondFactor } from "@/components/shared/second-factor"
import { authApi } from "@/lib/api"

interface Disable2FADialogProps {
  /** An account created with Google, GitHub or Discord has none: only the code is asked. */
  hasPassword: boolean
  onClose: () => void
  onDisabled: () => void
}

export function Disable2FADialog({ hasPassword, onClose, onDisabled }: Disable2FADialogProps) {
  const t = useTranslations("account")
  const factor = useSecondFactor()
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const ready = factor.ready && (!hasPassword || password.length > 0)

  const disable = async () => {
    if (!ready || saving) return
    setSaving(true)
    setError(null)
    try {
      const body = hasPassword ? { password } : {}
      if (await factor.run(async (code) => void (await authApi.disable2FA(body, code)))) onDisabled()
    } catch {
      setError(t(hasPassword ? "disable2FADialog.failedPassword" : "messages.twoFADisableError"))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{t("disable2FADialog.title")}</DialogTitle>
          <DialogDescription>{t("disable2FADialog.description")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {hasPassword && (
            <Input
              type="password"
              label={t("disable2FADialog.password")}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Enter") void disable() }}
              autoComplete="current-password"
              autoFocus
              disabled={saving}
            />
          )}
          <SecondFactorField factor={factor} disabled={saving} autoFocus={!hasPassword} onEnter={() => void disable()} />
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="secondary" onClick={onClose} disabled={saving}>{t("dialog.cancel")}</Button>
          <Button variant="danger" loading={saving} disabled={!ready} onClick={() => void disable()}>
            {t("security.deactivate")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
