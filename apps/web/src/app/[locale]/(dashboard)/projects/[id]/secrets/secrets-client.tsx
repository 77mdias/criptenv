"use client"

import { useEffect, useMemo, useState } from "react"
import { AlertTriangle } from "lucide-react"
import { useTranslations } from "next-intl"
import { useSearchParams } from "next/navigation"
import { usePathname, useRouter } from "@/i18n/navigation"
import { ConfirmActionDialog } from "@/components/shared/confirm-action-dialog"
import { EnvSelector } from "@/components/shared/env-selector"
import { ExportModal } from "@/components/shared/export-modal"
import { ImportModal } from "@/components/shared/import-modal"
import { PermissionDialog } from "@/components/shared/permission-dialog"
import { SecretDetailSheet } from "@/components/shared/secret-detail-sheet"
import { SecretForm } from "@/components/shared/secret-form"
import { SyncModal } from "@/components/shared/sync-modal"
import { ExpirationModal } from "@/components/shared/expiration-modal"
import { VaultUnlockPanel } from "@/components/shared/vault-unlock-panel"
import type { DecryptedSecret } from "@/components/shared/secret-row"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { canWriteProjectSecrets } from "@/lib/project-permissions"
import { isProductionEnvironment } from "@/lib/projects/environments"
import { setSecretInUrl, useSecretInUrl } from "@/lib/projects/secret-url"
import { AutoSyncNotice } from "./_components/auto-sync-notice"
import { SecretsEmptyState } from "./_components/secrets-empty-state"
import { SecretsErrorBanner } from "./_components/secrets-error-banner"
import { SecretsHeader } from "./_components/secrets-header"
import { SecretsLoadingState } from "./_components/secrets-loading-state"
import { UnlockedVaultPanel } from "./_components/unlocked-vault-panel"
import { ProductionGateDialog, useProductionGate } from "./production-gate"
import { useProjectSecrets } from "./use-project-secrets"

interface SecretsClientProps {
  projectId: string
}

export function SecretsClient({ projectId }: SecretsClientProps) {
  const t = useTranslations("secrets.client");
  const tProduction = useTranslations("secrets.production")
  const { state, actions } = useProjectSecrets(projectId)
  const productionName = isProductionEnvironment(state.activeEnv) ? state.activeEnvName : undefined
  const gate = useProductionGate()
  const canManageSecrets = canWriteProjectSecrets(state.project?.current_user_role)
  const [permissionOpen, setPermissionOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<DecryptedSecret | null>(null)
  const [bulkDeleteOpen, setBulkDeleteOpen] = useState(false)
  const [selection, setSelection] = useState<{ environmentId: string | null; keys: string[] }>({
    environmentId: null,
    keys: [],
  })
  const [query, setQuery] = useState("")
  const [rotateTarget, setRotateTarget] = useState<DecryptedSecret | null>(null)
  const searchParams = useSearchParams()
  const router = useRouter()
  const pathname = usePathname()
  // Links from before the name moved after the # still open the secret, and are rewritten below.
  const legacyKey = searchParams.get("key")
  const keyInUrl = useSecretInUrl()
  const detailKey = keyInUrl ?? legacyKey
  const envParam = searchParams.get("env")
  // `?sync=<integration-id>` comes from the Sync button on the integrations page.
  const syncParam = searchParams.get("sync")
  const [syncOpen, setSyncOpen] = useState(false)

  const replaceParams = (update: (params: URLSearchParams) => void) => {
    const params = new URLSearchParams(searchParams.toString())
    update(params)
    const query = params.toString()
    router.replace(`${pathname}${query ? `?${query}` : ""}${window.location.hash}`, { scroll: false })
  }
  const openDetails = (secret: DecryptedSecret) => setSecretInUrl(secret.key)
  const closeDetails = () => setSecretInUrl(null)

  const showPermission = () => setPermissionOpen(true)
  const guardedCreate = () => {
    if (!canManageSecrets) {
      showPermission()
      return
    }
    actions.openCreateForm()
  }
  const guardedImport = () => {
    if (!canManageSecrets) {
      showPermission()
      return
    }
    actions.setImportOpen(true)
  }
  const guardedSync = () => {
    if (!canManageSecrets) {
      showPermission()
      return
    }
    setSyncOpen(true)
  }
  const closeSync = () => {
    setSyncOpen(false)
    if (syncParam) replaceParams((params) => params.delete("sync"))
  }

  // Everything on the list (selection and bulk delete included) works on what the search leaves visible.
  const listedSecrets = useMemo(() => {
    const wanted = query.trim().toUpperCase()
    return state.secretsWithExpiration.filter((secret) => secret.key.toUpperCase().includes(wanted))
  }, [query, state.secretsWithExpiration])

  const selectedSecretKeys = useMemo(() => {
    if (!canManageSecrets || !state.isProjectUnlocked || selection.environmentId !== state.activeEnv?.id) {
      return []
    }

    const visibleKeys = new Set(listedSecrets.map((secret) => secret.key))
    return selection.keys.filter((key) => visibleKeys.has(key))
  }, [canManageSecrets, listedSecrets, selection, state.activeEnv?.id, state.isProjectUnlocked])

  const selectedSecrets = useMemo(() => {
    const selectedSet = new Set(selectedSecretKeys)
    return state.secretsWithExpiration.filter((secret) => selectedSet.has(secret.key))
  }, [selectedSecretKeys, state.secretsWithExpiration])

  // A key the environment does not have yet starts as Secret, like in the form; the others keep their type.
  const importEnvFile = (imported: DecryptedSecret[]) => {
    const kinds = new Map(state.visibleSecrets.map((secret) => [secret.key, secret.kind]))
    return actions.importSecrets(
      imported.map((secret) => ({ ...secret, kind: kinds.has(secret.key) ? kinds.get(secret.key) : "secret" })),
    )
  }

  // A child environment shows production values too, when it inherits them.
  const isProductionValue = (secret?: DecryptedSecret) =>
    Boolean(productionName) || isProductionEnvironment({ name: secret?.inheritedFrom ?? "" })
  const authorize = (production: boolean, ...access: Parameters<typeof actions.authorizeAccess>) =>
    !production
      ? actions.authorizeAccess(...access)
      : new Promise<boolean>((resolve) =>
          gate.ask(
            (confirmed) =>
              void confirmed.then(
                async () => resolve(await actions.authorizeAccess(...access)),
                () => undefined, // the dialog stays open for another try
              ),
            () => resolve(false),
          ),
        )
  const reveal = (secret: DecryptedSecret) => authorize(isProductionValue(secret), "secret.revealed", secret.key)
  const copy = (secret: DecryptedSecret) => {
    if (isProductionValue(secret)) gate.ask((confirmed) => void actions.copySecret(secret, confirmed))
    else void actions.copySecret(secret)
  }

  // Saved over, an inherited value becomes the child's own, which is not production: from there it would be
  // shown and copied without the password.
  const edit = (secret: DecryptedSecret) => {
    if (secret.inheritedFrom && isProductionValue(secret)) {
      gate.ask((confirmed) => void confirmed.then(() => actions.openEditForm(secret), () => undefined))
    } else actions.openEditForm(secret)
  }

  const revealVersion = (versionId: string) =>
    new Promise<string | null>((resolve) => {
      const open = async () => resolve(detailKey ? await actions.readVersion(detailKey, versionId) : null)
      if (productionName) gate.ask((confirmed) => void confirmed.then(open, () => undefined), () => resolve(null))
      else void open()
    })

  const clearSelection = () => setSelection({ environmentId: null, keys: [] })

  const handleSelectSecret = (secret: DecryptedSecret, selected: boolean) => {
    if (!canManageSecrets) return
    setSelection((current) => {
      const currentKeys = current.environmentId === state.activeEnv?.id ? current.keys : []
      if (selected) {
        return {
          environmentId: state.activeEnv?.id ?? null,
          keys: currentKeys.includes(secret.key) ? currentKeys : [...currentKeys, secret.key],
        }
      }
      return {
        environmentId: state.activeEnv?.id ?? null,
        keys: currentKeys.filter((key) => key !== secret.key),
      }
    })
  }

  const handleSelectAll = (selected: boolean) => {
    if (!canManageSecrets) return
    setSelection({
      environmentId: state.activeEnv?.id ?? null,
      // Inherited values belong to the parent: they are never selected for deletion.
      keys: selected ? listedSecrets.filter((secret) => !secret.inheritedFrom).map((secret) => secret.key) : [],
    })
  }

  const guardedBulkDelete = () => {
    if (!canManageSecrets) {
      showPermission()
      return
    }
    if (selectedSecretKeys.length === 0) return
    setBulkDeleteOpen(true)
  }

  useEffect(() => {
    const openNewSecret = () => {
      if (!canManageSecrets) {
        showPermission()
        return
      }
      actions.openCreateForm()
    }

    window.addEventListener("criptenv:new-secret", openNewSecret)
    return () => window.removeEventListener("criptenv:new-secret", openNewSecret)
  }, [actions, canManageSecrets])

  // `?env=` picks the environment once, then is dropped so the selector stays in charge. `?key=` moves after
  // the #. In one step: a second navigation cancels the one still running and would bring its parameter back.
  useEffect(() => {
    const environment = state.environments.find((item) => item.id === envParam)
    if (!environment && !legacyKey) return
    if (environment) actions.setActiveEnv(environment)
    if (legacyKey) setSecretInUrl(legacyKey)
    replaceParams((params) => {
      params.delete("key")
      if (environment) params.delete("env")
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [envParam, legacyKey, state.environments])

  if (state.loading) {
    return <SecretsLoadingState />
  }

  if (state.environments.length === 0) {
    return <SecretsEmptyState />
  }

  return (
    <div className="space-y-6">
      <SecretsHeader
        activeEnvName={state.activeEnvName}
        activeSecretCount={state.activeSecretCount}
        vaultVersion={state.vaultVersion}
        isProjectUnlocked={state.isProjectUnlocked}
        onImport={guardedImport}
        onExport={() => actions.setExportOpen(true)}
        onSync={guardedSync}
        onRefresh={actions.refreshVault}
        onCreate={guardedCreate}
      />

      {state.error && <SecretsErrorBanner message={state.error} />}

      <AutoSyncNotice
        results={state.autoSyncResults}
        onResend={actions.resendAutoSync}
        onDismiss={actions.dismissAutoSync}
      />

      <EnvSelector
        environments={state.environments}
        activeEnvironmentId={state.activeEnv?.id ?? null}
        secretCounts={state.secretCounts}
        onSelect={actions.setActiveEnv}
      />

      {productionName && (
        <p className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm font-medium text-(--text-primary)">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" aria-hidden />
          {tProduction("notice", { environment: productionName })}
        </p>
      )}

      {state.isProjectUnlocked && state.activeEnv?.parent_id && state.unsetKeys.length > 0 && (
        <Card className="p-4">
          <p className="text-sm font-medium text-(--text-primary)">{t("unsetPanelTitle")}</p>
          <p className="mb-3 text-xs text-(--text-secondary)">{t("unsetPanelBody")}</p>
          <ul className="flex flex-wrap gap-2">
            {state.unsetKeys.map((key) => (
              <li key={key} className="flex items-center gap-2 rounded-lg border border-(--border) px-2 py-1">
                <span className="font-mono text-xs text-(--text-primary)">{key}</span>
                {canManageSecrets && (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={state.saving}
                    aria-label={t("restoreKey", { key })}
                    onClick={() => void actions.restoreSecret(key)}
                  >
                    {t("restore")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {!state.isProjectUnlocked ? (
        <VaultUnlockPanel
          vaultConfig={state.project?.vault_config}
          onUnlock={actions.unlockVault}
          onUnlockFailed={actions.reportUnlockFailure}
        />
      ) : (
        <UnlockedVaultPanel
          // A new environment starts with every value hidden.
          key={state.activeEnv?.id}
          onReveal={reveal}
          secrets={listedSecrets}
          total={state.secretsWithExpiration.length}
          query={query}
          onQueryChange={setQuery}
          environmentName={state.activeEnvName}
          emptyCommand={
            canManageSecrets && state.activeEnv
              ? `criptenv set API_URL=https://... -p ${projectId} -e ${state.activeEnv.name}`
              : undefined
          }
          busy={state.vaultLoading || state.saving}
          canManageSecrets={canManageSecrets}
          selectedKeys={selectedSecretKeys}
          onSelectChange={handleSelectSecret}
          onSelectAllChange={handleSelectAll}
          onClearSelection={clearSelection}
          onBulkDelete={guardedBulkDelete}
          onCopy={copy}
          onEdit={edit}
          onDelete={setDeleteTarget}
          onCreate={guardedCreate}
          onRotate={setRotateTarget}
          onSetExpiration={actions.openExpirationModal}
          onOpenDetails={openDetails}
          onLock={actions.lockVault}
        />
      )}

      <SecretDetailSheet
        projectId={projectId}
        environment={state.activeEnv}
        secretKey={detailKey}
        secret={state.secretsWithExpiration.find((secret) => secret.key === detailKey)}
        expiration={state.expirations.find(
          (item) => item.environment_id === state.activeEnv?.id && item.secret_key === detailKey
        )}
        canManageSecrets={canManageSecrets}
        historyVersion={state.vaultVersion}
        onRevealVersion={revealVersion}
        onCopy={copy}
        onRotate={setRotateTarget}
        onSetExpiration={actions.openExpirationModal}
        onClose={closeDetails}
      />
      <SecretForm
        open={state.formOpen}
        title={state.editingSecret ? t("editSecret") : t("newSecret")}
        initialValue={state.editingSecret}
        loading={state.saving || state.vaultLoading}
        productionName={productionName}
        onReveal={() => (state.editingSecret ? reveal(state.editingSecret) : Promise.resolve(false))}
        onOpenChange={actions.setFormOpen}
        onSubmit={actions.saveSecret}
      />
      {state.expirationModalOpen && state.expirationSecret && (
        <ExpirationModal
          secretKey={state.expirationSecret.key}
          expiration={state.expirations.find(
            (item) => item.environment_id === state.activeEnv?.id && item.secret_key === state.expirationSecret?.key
          )}
          onClose={actions.closeExpirationModal}
          onSave={actions.saveExpiration}
          onDelete={actions.deleteExpiration}
        />
      )}
      <ConfirmActionDialog
        open={Boolean(deleteTarget?.inheritedFrom)}
        title={t("unsetTitle", { key: deleteTarget?.key ?? "" })}
        description={
          deleteTarget?.inheritedFrom
            ? t("unsetDescription", { key: deleteTarget.key, env: deleteTarget.inheritedFrom })
            : ""
        }
        confirmLabel={t("unsetConfirm")}
        loading={state.saving}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        onConfirm={async () => {
          if (!deleteTarget) return
          await actions.unsetSecret(deleteTarget)
          setDeleteTarget(null)
        }}
      />
      <ConfirmActionDialog
        open={Boolean(deleteTarget) && !deleteTarget?.inheritedFrom}
        title={t("removeSecret")}
        description={
          deleteTarget
            ? t("removeDescription", { key: deleteTarget.key })
            : ""
        }
        confirmLabel={t("remove")}
        destructive
        secondFactor
        loading={state.saving}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        onConfirm={async (twoFactorCode) => {
          if (!deleteTarget) return
          await actions.deleteSecret(deleteTarget, twoFactorCode)
          setDeleteTarget(null)
        }}
      />
      <ConfirmActionDialog
        open={bulkDeleteOpen}
        title={t("deleteSelected")}
        description={
          selectedSecrets.length > 0
            ? t("bulkDeleteDescription", { count: selectedSecrets.length, env: state.activeEnvName })
            : ""
        }
        confirmLabel={t("bulkDeleteConfirm", { count: selectedSecrets.length })}
        destructive
        secondFactor
        loading={state.saving}
        onOpenChange={(open) => setBulkDeleteOpen(open)}
        onConfirm={async (twoFactorCode) => {
          const keysToDelete = selectedSecrets.map((secret) => secret.key)
          if (keysToDelete.length === 0) return
          await actions.deleteSecrets(keysToDelete, twoFactorCode)
          clearSelection()
          setBulkDeleteOpen(false)
        }}
      />
      <ConfirmActionDialog
        open={Boolean(rotateTarget)}
        title={t("rotateSecret")}
        description={
          rotateTarget
            ? t("rotateDescription", { key: rotateTarget.key })
            : ""
        }
        confirmLabel={t("rotate")}
        loading={state.saving}
        onOpenChange={(open) => {
          if (!open) setRotateTarget(null)
        }}
        onConfirm={async () => {
          if (!rotateTarget) return
          await actions.rotateSecret(rotateTarget)
          setRotateTarget(null)
        }}
      />
      <ProductionGateDialog
        waiting={gate.waiting}
        vaultConfig={state.project?.vault_config}
        onClose={gate.close}
        onWrongPassword={actions.reportUnlockFailure}
      />
      <PermissionDialog open={permissionOpen} onOpenChange={setPermissionOpen} />
      <ImportModal
        open={state.importOpen}
        productionName={productionName}
        onOpenChange={actions.setImportOpen}
        onImport={importEnvFile}
      />
      <SyncModal
        open={state.isProjectUnlocked && canManageSecrets && (syncOpen || Boolean(syncParam))}
        onOpenChange={(open) => (open ? setSyncOpen(true) : closeSync())}
        projectId={projectId}
        environmentName={state.activeEnv?.name ?? ""}
        productionName={productionName}
        // A child sends what it resolves to, inherited values included.
        secrets={state.visibleSecrets}
        // What was just pulled from the provider is not sent straight back to it.
        onImport={(pulled) => actions.importSecrets(pulled, { autoSync: false })}
        initialIntegrationId={syncParam}
      />
      <ExportModal
        open={state.exportOpen}
        onOpenChange={actions.setExportOpen}
        authorize={() => authorize(state.visibleSecrets.some(isProductionValue), "vault.exported")}
        secrets={state.visibleSecrets}
      />
    </div>
  )
}
