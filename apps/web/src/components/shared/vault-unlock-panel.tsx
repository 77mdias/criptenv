"use client"

import { FormEvent, useState } from "react"
import { useTranslations } from "next-intl"
import { KeyRound, Lock } from "lucide-react"
import { Button } from "@/components/ui/button"
import { PasswordInput } from "@/components/ui/password-input"
import { Card } from "@/components/ui/card"
import { unlockProjectVault, type ProjectVaultConfig, type ProjectVaultMaterial } from "@/lib/crypto"

interface VaultUnlockPanelProps {
  vaultConfig?: ProjectVaultConfig | null
  onUnlock: (material: ProjectVaultMaterial) => void
  onUnlockFailed?: () => void
}

export function VaultUnlockPanel({ vaultConfig, onUnlock, onUnlockFailed }: VaultUnlockPanelProps) {
  const t = useTranslations("secrets.unlock")
  const [password, setPassword] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!password || !vaultConfig) return

    setLoading(true)
    setError(null)
    try {
      const material = await unlockProjectVault(password, vaultConfig)
      setPassword("")
      onUnlock(material)
    } catch {
      setError(t("unlockError"))
      onUnlockFailed?.()
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card className="mx-auto max-w-xl">
      <div className="mb-6 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[var(--background-muted)]">
          <Lock className="h-5 w-5 text-[var(--text-tertiary)]" />
        </div>
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-[var(--text-primary)]">
            {t("title")}
          </h2>
          <p className="font-mono text-xs text-[var(--text-muted)]">
            {t("description")}
          </p>
        </div>
      </div>

      <form onSubmit={submit} className="space-y-4">
        <PasswordInput
          label={t("password")}
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={error ?? undefined}
          icon={KeyRound}
        />
        {!vaultConfig && (
          <p className="font-mono text-xs text-red-600">
            {t("noConfig")}
          </p>
        )}
        <Button type="submit" loading={loading} disabled={!password || !vaultConfig} fullWidth>
          {t("submit")}
        </Button>
      </form>
    </Card>
  )
}
