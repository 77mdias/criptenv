"use client"

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslations } from "next-intl"
import { KeyRound } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { PasswordInput } from "@/components/ui/password-input"
import { unlockProjectVault, type ProjectVaultConfig } from "@/lib/crypto"
import { useCryptoStore } from "@/stores/crypto"

/** How long a typed vault password is good for before production asks for it again. */
export const PASSWORD_GRACE_MS = 5 * 60_000

/**
 * Receives the check of the password still running, so a copy can start inside the click that confirms
 * (see copyWhenReady). Called once per attempt: a rejected one must release nothing.
 */
type Release = (confirmed: Promise<void>) => void

interface Waiting {
  release: Release
  cancel: () => void
}

/**
 * Asks for the vault password again before a production value is shown, copied or downloaded. It stops who
 * finds the vault open on an unattended screen, not who can run code in the page: the key is in memory.
 */
export function useProductionGate() {
  const [waiting, setWaiting] = useState<Waiting | null>(null)
  const ask = useCallback((release: Release, cancel: () => void = () => {}) => {
    const typedAt = useCryptoStore.getState().passwordAt
    if (typedAt !== null && Date.now() - typedAt < PASSWORD_GRACE_MS) release(Promise.resolve())
    else setWaiting({ release, cancel })
  }, [])
  return { ask, waiting, close: useCallback(() => setWaiting(null), []) }
}

interface ProductionGateDialogProps {
  waiting: Waiting | null
  vaultConfig?: ProjectVaultConfig | null
  onClose: () => void
  onWrongPassword: () => void
}

export function ProductionGateDialog({ waiting, ...props }: ProductionGateDialogProps) {
  // Mounted only while asking: the typed password and its error never outlive the dialog.
  return waiting ? <GateBody waiting={waiting} {...props} /> : null
}

function GateBody({ waiting, vaultConfig, onClose, onWrongPassword }: ProductionGateDialogProps & { waiting: Waiting }) {
  const t = useTranslations("secrets.productionGate")
  const confirmPassword = useCryptoStore((state) => state.confirmPassword)
  const [password, setPassword] = useState("")
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState(false)
  // There is no Radix trigger to give the focus back to. Read before the password field takes it.
  const [opener] = useState(() => document.activeElement as HTMLElement | null)
  const open = useRef(true)
  useEffect(() => {
    open.current = true
    return () => {
      open.current = false
    }
  }, [])

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!password || !vaultConfig || checking) return
    setChecking(true)
    setError(false)
    const confirmed = unlockProjectVault(password, vaultConfig).then(() => {
      // Cancelled while the password was being checked: even the right one releases nothing.
      if (!open.current) throw new Error("cancelled")
      confirmPassword()
    })
    waiting.release(confirmed)
    confirmed.then(onClose, () => {
      if (!open.current) return
      setChecking(false)
      setError(true)
      onWrongPassword()
    })
  }

  const cancel = () => {
    waiting.cancel()
    onClose()
  }

  return (
    <Dialog open onOpenChange={(open) => !open && cancel()}>
      <DialogContent
        className="max-w-md"
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          if (opener?.isConnected) opener.focus()
        }}
      >
        <DialogHeader>
          <DialogTitle>{t("title")}</DialogTitle>
          <DialogDescription>{t("description")}</DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={submit}>
          <PasswordInput
            label={t("password")}
            autoComplete="current-password"
            autoFocus
            required
            icon={KeyRound}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={error ? t("wrong") : undefined}
          />
          <DialogFooter>
            <Button type="button" variant="secondary" onClick={cancel}>
              {t("cancel")}
            </Button>
            <Button type="submit" loading={checking} disabled={!password}>
              {t("confirm")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
