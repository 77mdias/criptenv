"use client"

import { useEffect, useRef, useState } from "react"
import { useTranslations } from "next-intl"
import { Input } from "@/components/ui/input"
import { twoFactorRefusal } from "@/lib/api/client"
import { useAuthStore } from "@/stores/auth"

// Authenticator codes have 6 digits; backup codes are longer.
const MIN_CODE_LENGTH = 6

interface SecondFactor {
  /** Show <SecondFactorField> and wait for the code. */
  needed: boolean
  /** Nothing is missing to run the action. */
  ready: boolean
  code: string
  setCode: (code: string) => void
  error: string | null
  /**
   * Runs the action with the code. A missing or wrong code is shown at the field and resolves false; any
   * other failure is thrown.
   */
  run: (action: (code?: string) => void | Promise<void>) => Promise<boolean>
}

/** The 2FA code of an action the API guards with it (deleting a secret, a project, the account). */
export function useSecondFactor(guarded = true): SecondFactor {
  const t = useTranslations("account")
  const hasTwoFactor = useAuthStore((state) => state.user?.two_factor_enabled === true)
  // The API asked for a code this page did not expect (2FA turned on in another tab).
  const [asked, setAsked] = useState(false)
  const [code, setCode] = useState("")
  const [error, setError] = useState<string | null>(null)
  const needed = guarded && (hasTwoFactor || asked)

  const run: SecondFactor["run"] = async (action) => {
    setError(null)
    try {
      await action(needed ? code.trim() : undefined)
      return true
    } catch (err) {
      const refusal = guarded ? twoFactorRefusal(err) : null
      if (!refusal) throw err
      if (refusal === "required") setAsked(true)
      setCode("")
      setError(
        refusal === "required"
          ? t("dialog.twoFactorRequired")
          : refusal === "invalid"
            ? t("dialog.twoFactorInvalid")
            : t("dialog.twoFactorLocked"),
      )
      return false
    }
  }

  return { needed, ready: !needed || code.trim().length >= MIN_CODE_LENGTH, code, setCode, error, run }
}

interface SecondFactorFieldProps {
  factor: SecondFactor
  disabled?: boolean
  autoFocus?: boolean
  onEnter: () => void
}

/** Renders nothing for an account without 2FA. */
export function SecondFactorField({ factor, disabled, autoFocus, onEnter }: SecondFactorFieldProps) {
  const t = useTranslations("account")
  const input = useRef<HTMLInputElement>(null)
  // Back to the field after a refusal: the click left the focus on the confirm button.
  useEffect(() => {
    if (factor.error && !disabled) input.current?.focus()
  }, [factor.error, disabled])
  if (!factor.needed) return null
  return (
    <Input
      ref={input}
      label={t("dialog.twoFactorLabel")}
      value={factor.code}
      onChange={(event) => factor.setCode(event.target.value)}
      onKeyDown={(event) => {
        if (event.key === "Enter") onEnter()
      }}
      autoComplete="one-time-code"
      autoFocus={autoFocus}
      maxLength={16}
      disabled={disabled}
      error={factor.error ?? undefined}
      helperText={t("dialog.twoFactorHelp")}
    />
  )
}
