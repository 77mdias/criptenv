"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { createAutoSyncRunner, removedKeys, type AutoSyncResult } from "@/lib/auto-sync"
import { useTranslations } from "next-intl"
import { MANUAL_ROTATION_REASON } from "@/components/shared/secret-detail-sheet"
import type { SecretFormValue } from "@/components/shared/secret-form"
import type { DecryptedSecret } from "@/components/shared/secret-row"
import {
  applySecretCountMetadata,
  setEnvironmentSecretMetadata,
  syncSecretCountState,
  type SecretCountMetadata,
  type SecretCountState,
} from "@/components/shared/secret-counts"
import { decrypt, deriveProjectEnvironmentKey, encrypt } from "@/lib/crypto"
import { environmentsApi, peekCached, projectsApi, rotationApi, vaultApi } from "@/lib/api"
import { twoFactorRefusal, type VaultAccessAction } from "@/lib/api/client"
import { copyWhenReady } from "@/lib/clipboard"
import { useEnvironmentLabel } from "@/lib/projects/environment-label"
import { initialEnvironment } from "@/lib/projects/environments"
import { useCryptoStore } from "@/stores/crypto"
import { toast } from "@/stores/toast"
import type {
  Environment,
  EnvironmentListResponse,
  Project,
  SecretExpiration,
  VaultBlob,
  VaultResolvedBlob,
} from "@/lib/api"
import { decryptResolved, decryptVault, encryptVault, mergeInherited, sortSecrets } from "./vault-crypto"

interface UseProjectSecretsResult {
  state: {
    project: Project | null
    environments: Environment[]
    activeEnv: Environment | null
    /** The open environment's own secrets (a child's overrides only): what a save pushes back. */
    secrets: DecryptedSecret[]
    /** What the environment resolves to: a child's own secrets plus what it inherits. */
    visibleSecrets: DecryptedSecret[]
    /** Child environments: inherited keys hidden here (the parent keeps them). */
    unsetKeys: string[]
    secretsWithExpiration: DecryptedSecret[]
    expirations: SecretExpiration[]
    secretCounts: Record<string, number>
    activeEnvName: string
    activeSecretCount: number
    vaultVersion: number
    loading: boolean
    vaultLoading: boolean
    saving: boolean
    error: string | null
    isProjectUnlocked: boolean
    formOpen: boolean
    editingSecret: DecryptedSecret | null
    importOpen: boolean
    exportOpen: boolean
    expirationModalOpen: boolean
    expirationSecret: DecryptedSecret | null
    /** Outcome of the automatic send to hosting after the last save; null when nothing was sent. */
    autoSyncResults: AutoSyncResult[] | null
  }
  actions: {
    setActiveEnv: (environment: Environment) => void
    openCreateForm: () => void
    openEditForm: (secret: DecryptedSecret) => void
    setFormOpen: (open: boolean) => void
    setImportOpen: (open: boolean) => void
    setExportOpen: (open: boolean) => void
    refreshVault: () => void
    unlockVault: (material: { keyMaterial: CryptoKey; vaultProof: string }) => void
    lockVault: () => void
    saveSecret: (secret: SecretFormValue) => Promise<void>
    /** Rejects with the API's 2FA refusal (see twoFactorRefusal) so the confirm dialog can show it. */
    deleteSecret: (secret: DecryptedSecret, twoFactorCode?: string) => Promise<void>
    deleteSecrets: (keys: string[], twoFactorCode?: string) => Promise<void>
    /** Child environments: hide an inherited key here, without touching the parent. */
    unsetSecret: (secret: DecryptedSecret) => Promise<void>
    /** Child environments: inherit a hidden key again. */
    restoreSecret: (key: string) => Promise<void>
    /** Resolves false when the vault write failed (the error is in `state.error`). */
    importSecrets: (importedSecrets: DecryptedSecret[], options?: { autoSync?: boolean }) => Promise<boolean>
    dismissAutoSync: () => void
    /** Sends the open environment again to its bound connections, with the removals still owed. */
    resendAutoSync: () => void
    /** `confirmed`: a password check still running; nothing is recorded or copied if it rejects. */
    copySecret: (secret: DecryptedSecret, confirmed?: Promise<void>) => Promise<void>
    /** Records the access first; false (with a notice) when that fails, and the value must stay hidden. */
    authorizeAccess: (action: VaultAccessAction, secretKey?: string) => Promise<boolean>
    reportUnlockFailure: () => void
    /** Decrypts a previous value, or null (with a notice). The server records the read itself. */
    readVersion: (secretKey: string, versionId: string) => Promise<string | null>
    rotateSecret: (secret: DecryptedSecret) => Promise<void>
    openExpirationModal: (secret: DecryptedSecret) => void
    closeExpirationModal: () => void
    saveExpiration: (days: number, policy: string, notifyDays: number) => Promise<void>
    deleteExpiration: () => Promise<void>
  }
}

function getErrorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

export function useProjectSecrets(projectId: string): UseProjectSecretsResult {
  const cachedEnvironments = peekCached<EnvironmentListResponse>(
    `/api/v1/projects/${projectId}/environments`
  )
  const cachedProject = peekCached<Project>(`/api/v1/projects/${projectId}`)
  const {
    projectId: unlockedProjectId,
    keyMaterial,
    vaultProof,
    isUnlocked,
    unlockProject,
    clearSession,
  } = useCryptoStore()

  const isProjectUnlocked = isUnlocked && unlockedProjectId === projectId && Boolean(keyMaterial && vaultProof)
  const copyTimersRef = useRef<number[]>([])
  const t = useTranslations("secrets.client.errors")
  const tRow = useTranslations("secrets.row")
  const tDetail = useTranslations("secrets.detail")
  const environmentLabel = useEnvironmentLabel()

  const [project, setProject] = useState<Project | null>(cachedProject)
  const [environments, setEnvironments] = useState<Environment[]>(cachedEnvironments?.environments ?? [])
  const [activeEnv, setActiveEnvState] = useState<Environment | null>(
    initialEnvironment(cachedEnvironments?.environments ?? [])
  )
  const [secrets, setSecrets] = useState<DecryptedSecret[]>([])
  const [resolved, setResolved] = useState<DecryptedSecret[]>([])
  const [unsetKeys, setUnsetKeys] = useState<string[]>([])
  const [expirations, setExpirations] = useState<SecretExpiration[]>([])
  const [secretCountState, setSecretCountState] = useState<SecretCountState>(() =>
    syncSecretCountState(cachedEnvironments?.environments ?? [])
  )
  const [vaultVersion, setVaultVersion] = useState(0)
  // Whose values are on hand, or null. A save writes the whole environment, so it only starts from that
  // environment's own values, loaded: otherwise it would drop, or mix up, everything else in there.
  const [loadedFor, setLoadedFor] = useState<string | null>(null)
  const activeEnvIdRef = useRef(activeEnv?.id)
  const [loading, setLoading] = useState(true)
  const [vaultLoading, setVaultLoading] = useState(
    Boolean(cachedEnvironments && cachedEnvironments.environments.length > 0)
  )
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [formOpen, setFormOpenState] = useState(false)
  const [editingSecret, setEditingSecret] = useState<DecryptedSecret | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [expirationModalOpen, setExpirationModalOpen] = useState(false)
  const [expirationSecret, setExpirationSecret] = useState<DecryptedSecret | null>(null)
  const [autoSyncResults, setAutoSyncResults] = useState<AutoSyncResult[] | null>(null)
  // Only the latest save may report: an older send that answers late must not replace it.
  const autoSyncRunRef = useRef(0)
  // Sends run one at a time, in save order, and remember the removals a failed send still owes.
  const autoSync = useMemo(() => createAutoSyncRunner(projectId), [projectId])

  const refreshExpirations = useCallback(async () => {
    const data = await rotationApi.listExpiring(projectId, { days: 365, includeExpired: true })
    setExpirations(data.items)
  }, [projectId])

  const forgetValues = useCallback(() => {
    setSecrets([])
    setResolved([])
    setLoadedFor(null)
  }, [])

  const applyVaultPull = useCallback(
    async (
      environment: Environment,
      blobs: VaultBlob[],
      version: number,
      // Child environments: the hidden keys and the resolved view (own + inherited blobs).
      inheritance?: { unsetKeys: string[]; resolvedBlobs: VaultResolvedBlob[] },
    ) => {
      setSecretCountState((currentState) =>
        setEnvironmentSecretMetadata(currentState, environment.id, blobs.length, version)
      )

      let own: DecryptedSecret[] = []
      let all: DecryptedSecret[] = []
      if (keyMaterial) {
        // Inherited values are encrypted with the key of the environment holding them.
        const keys = new Map<string, Promise<CryptoKey>>()
        const keyFor = (environmentId: string) => {
          if (!keys.has(environmentId)) keys.set(environmentId, deriveProjectEnvironmentKey(keyMaterial, environmentId))
          return keys.get(environmentId)!
        }
        own = await decryptVault(blobs, await keyFor(environment.id))
        if (inheritance) all = await decryptResolved(inheritance.resolvedBlobs, keyFor)
      }

      // Meanwhile the person may have gone to another environment, or locked the vault.
      if (activeEnvIdRef.current !== environment.id || useCryptoStore.getState().keyMaterial !== keyMaterial) return
      setVaultVersion(version)
      setUnsetKeys(inheritance?.unsetKeys ?? [])
      setSecrets(own)
      setResolved(all)
      setLoadedFor(keyMaterial ? environment.id : null)
    },
    [keyMaterial]
  )

  const fetchInheritance = useCallback(
    async (environment: Environment) => {
      if (!environment.parent_id) return undefined
      const data = await vaultApi.resolved(projectId, environment.id)
      return { unsetKeys: data.unset_keys, resolvedBlobs: data.blobs }
    },
    [projectId]
  )

  const loadVault = useCallback(
    async (environment: Environment, wanted: () => boolean = () => true) => {
      const shouldApply = () => wanted() && activeEnvIdRef.current === environment.id
      if (!shouldApply()) return
      setVaultLoading(true)
      setError(null)
      try {
        const [data, inheritance] = await Promise.all([
          vaultApi.pull(projectId, environment.id),
          fetchInheritance(environment),
        ])
        if (!shouldApply()) return
        await applyVaultPull(environment, data.blobs, data.version, inheritance)
      } catch (err) {
        if (!shouldApply()) return
        forgetValues()
        setError(getErrorMessage(err, t("loadSecrets")))
      } finally {
        if (shouldApply()) {
          setVaultLoading(false)
        }
      }
    },
    [applyVaultPull, fetchInheritance, forgetValues, projectId, t]
  )

  useEffect(() => {
    let cancelled = false

    const loadProject = async () => {
      try {
        const data = await projectsApi.get(projectId)
        if (!cancelled) setProject(data)
      } catch (err) {
        if (!cancelled) setError(getErrorMessage(err, t("loadProject")))
      }
    }

    const loadRotationData = async () => {
      try {
        const data = await rotationApi.listExpiring(projectId, {
          days: 365,
          includeExpired: true,
        })
        if (!cancelled) setExpirations(data.items)
      } catch {
        if (!cancelled) setExpirations([])
      }
    }

    const loadEnvironments = async () => {
      try {
        const data = await environmentsApi.list(projectId)
        if (cancelled) return

        setEnvironments(data.environments)
        setVaultLoading(data.environments.length > 0)
        setSecretCountState((currentState) =>
          data.environments.length === 0
            ? { counts: {}, versions: {} }
            : syncSecretCountState(data.environments, currentState)
        )
        // Keeps an environment already open (`?env=` or a tab): only a missing one is replaced.
        setActiveEnvState((current) =>
          data.environments.some((environment) => environment.id === current?.id)
            ? current
            : initialEnvironment(data.environments)
        )

        if (data.environments.length > 0) {
          const versionResults = await Promise.allSettled(
            data.environments.map(async (environment): Promise<SecretCountMetadata> => {
              const metadata = await vaultApi.getVersion(projectId, environment.id)

              return {
                environmentId: environment.id,
                count: metadata.blob_count,
                version: metadata.version,
              }
            })
          )

          if (cancelled) return

          const metadataUpdates = versionResults.flatMap((result) =>
            result.status === "fulfilled" ? [result.value] : []
          )

          if (metadataUpdates.length > 0) {
            setSecretCountState((currentState) =>
              applySecretCountMetadata(currentState, metadataUpdates)
            )
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(getErrorMessage(err, t("loadEnvironments")))
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadProject()
    void loadRotationData()
    void loadEnvironments()

    return () => {
      cancelled = true
    }
  }, [projectId, t])

  useEffect(() => {
    if (unlockedProjectId && unlockedProjectId !== projectId) {
      clearSession()
    }
  }, [clearSession, projectId, unlockedProjectId])

  useEffect(() => {
    activeEnvIdRef.current = activeEnv?.id
    if (!activeEnv) return

    let cancelled = false
    const timer = window.setTimeout(() => {
      void loadVault(activeEnv, () => !cancelled)
    }, 0)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [activeEnv, loadVault])

  useEffect(() => {
    return () => {
      for (const timer of copyTimersRef.current) {
        window.clearTimeout(timer)
      }
    }
  }, [])

  const isChild = Boolean(activeEnv?.parent_id)
  const visibleSecrets = isChild ? resolved : secrets

  const secretsWithExpiration = useMemo(() => {
    if (!activeEnv) return visibleSecrets

    const expirationByKey = new Map(
      expirations
        .filter((item) => item.environment_id === activeEnv.id)
        .map((item) => [item.secret_key, item])
    )

    return visibleSecrets.map((secret) => {
      const expiration = secret.inheritedFrom ? undefined : expirationByKey.get(secret.key)
      if (!expiration) return secret

      return {
        ...secret,
        expiresAt: expiration.expires_at,
        daysUntilExpiration: expiration.days_until_expiration,
        isExpired: Boolean(expiration.is_expired),
      }
    })
  }, [activeEnv, expirations, visibleSecrets])

  const activeEnvName = environmentLabel(activeEnv)
  // A child counts what it resolves to; the stored count is its overrides only.
  const activeSecretCount = isChild
    ? visibleSecrets.length
    : activeEnv
      ? (secretCountState.counts[activeEnv.id] ?? secrets.length)
      : secrets.length

  const reportAutoSync = useCallback((sending: Promise<AutoSyncResult[]>) => {
    const run = ++autoSyncRunRef.current
    setAutoSyncResults(null)
    void sending.then((results) => {
      if (run === autoSyncRunRef.current) setAutoSyncResults(results.length > 0 ? results : null)
    })
  }, [])

  const pushSecrets = useCallback(
    async (
      nextSecrets: DecryptedSecret[],
      // `twoFactor`: this push drops a secret, so it carries the 2FA code and its caller handles a refusal.
      // `unsetKeys`: a child's new list of hidden inherited keys (default: the current one).
      options?: { autoSync?: boolean; twoFactor?: { code?: string }; unsetKeys?: string[] },
    ): Promise<boolean> => {
      if (!activeEnv || !keyMaterial || !vaultProof) return false
      if (loadedFor !== activeEnv.id) {
        setError(t("loadSecrets"))
        return false
      }

      setSaving(true)
      setError(null)
      try {
        const envKey = await deriveProjectEnvironmentKey(keyMaterial, activeEnv.id)
        const blobs = await encryptVault(nextSecrets, envKey, vaultVersion + 1, secrets)
        const nextUnset = options?.unsetKeys ?? unsetKeys
        const data = await vaultApi.push(
          projectId,
          activeEnv.id,
          {
            blobs,
            vault_proof: vaultProof,
            expected_version: vaultVersion,
            ...(activeEnv.parent_id ? { unset_keys: nextUnset } : {}),
          },
          options?.twoFactor?.code,
        )
        await applyVaultPull(activeEnv, data.blobs, data.version, await fetchInheritance(activeEnv))
        if (options?.autoSync !== false) {
          // Hosting gets what the environment resolves to: a child's inherited values too.
          const before = activeEnv.parent_id ? resolved : secrets
          const after = activeEnv.parent_id ? mergeInherited(nextSecrets, resolved, nextUnset) : nextSecrets
          // Not awaited: the save is done; hosting is told afterwards and a failure there only shows a notice.
          reportAutoSync(autoSync(activeEnv.id, after, removedKeys(before, after)))
        }
        return true
      } catch (err) {
        if (options?.twoFactor && twoFactorRefusal(err)) throw err
        setError(getErrorMessage(err, t("saveSecrets")))
        return false
      } finally {
        setSaving(false)
      }
    },
    [
      activeEnv, applyVaultPull, autoSync, fetchInheritance, keyMaterial, loadedFor, projectId, reportAutoSync,
      resolved, secrets, t, unsetKeys, vaultProof, vaultVersion,
    ]
  )

  const dismissAutoSync = useCallback(() => {
    autoSyncRunRef.current += 1
    setAutoSyncResults(null)
  }, [])

  const resendAutoSync = useCallback(() => {
    if (activeEnv) reportAutoSync(autoSync(activeEnv.id, visibleSecrets, []))
  }, [activeEnv, autoSync, reportAutoSync, visibleSecrets])

  const openCreateForm = useCallback(() => {
    setEditingSecret(null)
    setFormOpenState(true)
  }, [])

  const openEditForm = useCallback((secret: DecryptedSecret) => {
    setEditingSecret(secret)
    setFormOpenState(true)
  }, [])

  const setFormOpen = useCallback((open: boolean) => {
    setFormOpenState(open)
    if (!open) setEditingSecret(null)
  }, [])

  const saveSecret = useCallback(
    async (secret: SecretFormValue) => {
      const nextSecrets = sortSecrets([
        ...secrets.filter((item) => item.key !== secret.key),
        { key: secret.key, value: secret.value, kind: secret.kind },
      ])

      await pushSecrets(nextSecrets)
      setFormOpenState(false)
      setEditingSecret(null)
    },
    [pushSecrets, secrets]
  )

  const deleteSecrets = useCallback(
    async (keys: string[], twoFactorCode?: string) => {
      if (keys.length === 0) return
      const keysToDelete = new Set(keys)
      await pushSecrets(secrets.filter((item) => !keysToDelete.has(item.key)), { twoFactor: { code: twoFactorCode } })
    },
    [pushSecrets, secrets]
  )

  const deleteSecret = useCallback(
    async (secret: DecryptedSecret, twoFactorCode?: string) => {
      await deleteSecrets([secret.key], twoFactorCode)
    },
    [deleteSecrets]
  )

  const unsetSecret = useCallback(
    async (secret: DecryptedSecret) => {
      await pushSecrets(secrets.filter((item) => item.key !== secret.key), {
        unsetKeys: Array.from(new Set([...unsetKeys, secret.key])).sort(),
      })
    },
    [pushSecrets, secrets, unsetKeys]
  )

  const restoreSecret = useCallback(
    async (key: string) => {
      await pushSecrets(secrets, { unsetKeys: unsetKeys.filter((item) => item !== key) })
    },
    [pushSecrets, secrets, unsetKeys]
  )

  const importSecrets = useCallback(
    async (importedSecrets: DecryptedSecret[], options?: { autoSync?: boolean }) => {
      const merged = new Map(secrets.map((secret) => [secret.key, secret]))
      for (const secret of importedSecrets) {
        merged.set(secret.key, secret)
      }
      return pushSecrets(Array.from(merged.values()), options)
    },
    [pushSecrets, secrets]
  )

  const activeEnvId = activeEnv?.id
  const recordAccess = useCallback(
    async (action: VaultAccessAction, secretKey?: string) => {
      if (!activeEnvId) throw new Error("No environment open")
      await vaultApi.recordAccess(projectId, activeEnvId, action, secretKey)
    },
    [activeEnvId, projectId]
  )

  const authorizeAccess = useCallback(
    (action: VaultAccessAction, secretKey?: string) =>
      recordAccess(action, secretKey).then(
        () => true,
        () => {
          toast(tRow("notRecorded"))
          return false
        }
      ),
    [recordAccess, tRow]
  )

  // Nothing is released by these, so a failure to record them does not stop the person.
  const reportAccess = useCallback(
    (action: VaultAccessAction) => void recordAccess(action).catch(() => undefined),
    [recordAccess]
  )
  const reportUnlockFailure = useCallback(() => reportAccess("vault.unlock_failed"), [reportAccess])

  const copySecret = useCallback(async (secret: DecryptedSecret, confirmed: Promise<void> = Promise.resolve()) => {
    const recorded = confirmed.then(() => recordAccess("secret.copied", secret.key))
    try {
      await copyWhenReady(
        recorded.then(() => {
          // Locked meanwhile: nothing leaves a closed vault.
          if (useCryptoStore.getState().keyMaterial !== keyMaterial) throw new Error("locked")
          return secret.value
        })
      )
    } catch {
      // A wrong password is said where it was typed.
      if (await confirmed.then(() => false, () => true)) return
      toast(tRow(await recorded.then(() => "copyFailed" as const, () => "notRecorded" as const)))
      return
    }
    // Only now: after a refused copy, the previous secret is still there and must still be cleared.
    for (const timer of copyTimersRef.current) {
      window.clearTimeout(timer)
    }
    toast(tRow("copied", { key: secret.key }))

    copyTimersRef.current = [
      window.setTimeout(() => {
        navigator.clipboard.writeText("").catch(() => undefined)
      }, 30000),
    ]
  }, [keyMaterial, recordAccess, tRow])

  const rotateSecret = useCallback(
    async (secret: DecryptedSecret) => {
      if (!activeEnv || !keyMaterial || !vaultProof) return

      setSaving(true)
      setError(null)
      try {
        const newValue = crypto.randomUUID().replace(/-/g, "")
        const envKey = await deriveProjectEnvironmentKey(keyMaterial, activeEnv.id)
        const encrypted = await encrypt(newValue, envKey)
        await rotationApi.rotateSecret(projectId, activeEnv.id, secret.key, {
          // Send the ciphertext, never the plaintext: the server stores this
          // field as the blob's ciphertext and must not learn the secret.
          new_value: encrypted.ciphertext,
          iv: encrypted.iv,
          auth_tag: encrypted.authTag,
          reason: MANUAL_ROTATION_REASON,
          expected_version: vaultVersion,
        })
        // The rotation already saved the value and moved the version on: read it back, do not push again.
        await loadVault(activeEnv)
        // An auto-rotated one got a new deadline.
        void refreshExpirations().catch(() => undefined)
        const rotate = (item: DecryptedSecret) => (item.key === secret.key ? { ...item, value: newValue } : item)
        // Hosting gets what the environment resolves to, like after a save.
        reportAutoSync(autoSync(activeEnv.id, (activeEnv.parent_id ? resolved : secrets).map(rotate), []))
      } catch (err) {
        setError(getErrorMessage(err, t("rotateSecret")))
      } finally {
        setSaving(false)
      }
    },
    [activeEnv, autoSync, keyMaterial, loadVault, projectId, refreshExpirations, reportAutoSync, resolved, secrets, t, vaultProof, vaultVersion]
  )

  const readVersion = useCallback(
    async (secretKey: string, versionId: string) => {
      if (!activeEnvId || !keyMaterial) return null
      try {
        const [blob, envKey] = await Promise.all([
          rotationApi.readVersion(projectId, activeEnvId, secretKey, versionId),
          deriveProjectEnvironmentKey(keyMaterial, activeEnvId),
        ])
        const value = await decrypt(blob.ciphertext, envKey, blob.iv, blob.auth_tag)
        return useCryptoStore.getState().keyMaterial === keyMaterial ? value : null
      } catch {
        toast(tDetail("versionFailed"))
        return null
      }
    },
    [activeEnvId, keyMaterial, projectId, tDetail]
  )

  const openExpirationModal = useCallback((secret: DecryptedSecret) => {
    setExpirationSecret(secret)
    setExpirationModalOpen(true)
  }, [])

  const closeExpirationModal = useCallback(() => {
    setExpirationModalOpen(false)
    setExpirationSecret(null)
  }, [])

  const saveExpiration = useCallback(
    async (days: number, policy: string, notifyDays: number) => {
      if (!activeEnv || !expirationSecret) return
      const expiresAt = new Date()
      expiresAt.setDate(expiresAt.getDate() + days)
      await rotationApi.setExpiration(projectId, activeEnv.id, expirationSecret.key, {
        secret_key: expirationSecret.key,
        expires_at: expiresAt.toISOString(),
        rotation_policy: policy,
        notify_days_before: notifyDays,
      })
      await refreshExpirations()
    },
    [activeEnv, expirationSecret, projectId, refreshExpirations]
  )

  const deleteExpiration = useCallback(async () => {
    if (!activeEnv || !expirationSecret) return
    await rotationApi.deleteExpiration(projectId, activeEnv.id, expirationSecret.key)
    await refreshExpirations()
  }, [activeEnv, expirationSecret, projectId, refreshExpirations])

  const refreshVault = useCallback(() => {
    if (activeEnv) {
      void loadVault(activeEnv)
    }
  }, [activeEnv, loadVault])

  const setActiveEnv = useCallback((environment: Environment) => {
    setVaultLoading(true)
    // The values on hand belong to the environment being left: exported or sent now, they would be
    // recorded (and named) as the new one's.
    activeEnvIdRef.current = environment.id
    forgetValues()
    setActiveEnvState(environment)
    dismissAutoSync()
  }, [dismissAutoSync, forgetValues])

  const unlockVault = useCallback(
    (material: { keyMaterial: CryptoKey; vaultProof: string }) => {
      unlockProject(projectId, material.keyMaterial, material.vaultProof)
      reportAccess("vault.unlocked")
    },
    [projectId, reportAccess, unlockProject]
  )

  const lockVault = useCallback(() => {
    forgetValues()
    dismissAutoSync()
    clearSession()
    reportAccess("vault.locked")
  }, [clearSession, dismissAutoSync, forgetValues, reportAccess])

  return {
    state: {
      project,
      environments,
      activeEnv,
      secrets,
      visibleSecrets,
      unsetKeys,
      secretsWithExpiration,
      expirations,
      secretCounts: secretCountState.counts,
      activeEnvName,
      activeSecretCount,
      vaultVersion,
      loading,
      vaultLoading,
      saving,
      error,
      isProjectUnlocked,
      formOpen,
      editingSecret,
      importOpen,
      exportOpen,
      expirationModalOpen,
      expirationSecret,
      autoSyncResults,
    },
    actions: {
      setActiveEnv,
      openCreateForm,
      openEditForm,
      setFormOpen,
      setImportOpen,
      setExportOpen,
      refreshVault,
      unlockVault,
      lockVault,
      saveSecret,
      deleteSecret,
      deleteSecrets,
      unsetSecret,
      restoreSecret,
      importSecrets,
      dismissAutoSync,
      resendAutoSync,
      copySecret,
      authorizeAccess,
      reportUnlockFailure,
      readVersion,
      rotateSecret,
      openExpirationModal,
      closeExpirationModal,
      saveExpiration,
      deleteExpiration,
    },
  }
}
