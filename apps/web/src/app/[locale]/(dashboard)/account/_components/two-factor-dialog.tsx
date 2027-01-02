"use client"

import { useState } from "react"
import { useTranslations } from "next-intl"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { SecondFactorField, useSecondFactor } from "@/components/shared/second-factor"
import { authApi } from "@/lib/api"
import { passwordRefused } from "@/lib/api/client"

export interface TwoFactorSetup {
  secret_uri: string
  backup_codes: string[]
}

interface TwoFactorDialogProps {
  turnOn: boolean
  /** An account created with Google, GitHub or Discord has none to ask for. */
  hasPassword: boolean
  onClose: () => void
  /** What to configure the authenticator with, when `turnOn`. */
  onStarted: (setup: TwoFactorSetup) => void
  onDisabled: () => void
}

/** Turning 2FA on or off asks for the password; turning it off asks for a code too. */
export function TwoFactorDialog({ turnOn, hasPassword, onClose, onStarted, onDisabled }: TwoFactorDialogProps) {
  const t = useTranslations("account")
  const factor = useSecondFactor()
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const ready = factor.ready && (!hasPassword || password.length > 0)

  const submit = async () => {
    if (!ready || saving) return
    setSaving(true)
    setError(null)
    try {
      const body = hasPassword ? { password } : {}
      await factor.run(async (code) => {
        if (turnOn) {
          onStarted(await authApi.setup2FA(body, code))
        } else {
          await authApi.disable2FA(body, code)
          onDisabled()
        }
      })
    } catch (err) {
      if (passwordRefused(err)) setError(t("twoFactorDialog.wrongPassword"))
      else setError(turnOn ? t("messages.twoFASetupError") : t("messages.twoFADisableError"))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{turnOn ? t("twoFactorDialog.onTitle") : t("twoFactorDialog.offTitle")}</DialogTitle>
          <DialogDescription>{turnOn ? t("twoFactorDialog.onDescription") : t("twoFactorDialog.offDescription")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {hasPassword && (
            <Input
              type="password"
              label={t("twoFactorDialog.password")}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Enter") void submit() }}
              autoComplete="current-password"
              autoFocus
              disabled={saving}
            />
          )}
          <SecondFactorField factor={factor} disabled={saving} autoFocus={!hasPassword} onEnter={() => void submit()} />
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="secondary" onClick={onClose} disabled={saving}>{t("dialog.cancel")}</Button>
          <Button variant={turnOn ? "primary" : "danger"} loading={saving} disabled={!ready} onClick={() => void submit()}>
            {turnOn ? t("security.activate") : t("security.deactivate")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
