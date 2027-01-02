import { useCallback, useMemo } from "react"
import { useLocale, useTranslations } from "next-intl"

/** Every event a project's trail can hold, as the API names it. */
export const AUDIT_ACTION_CODES = [
  "alert_settings.test_webhook",
  "api_key.created",
  "api_key.revoked",
  "api_key.updated",
  "environment.archived",
  "environment.created",
  "environment.deleted",
  "environment.expired",
  "environment.updated",
  "expiration.deleted",
  "expiration.set",
  "integration.created",
  "integration.deleted",
  "integration.deploy_triggered",
  "integration.synced.pull",
  "integration.synced.push",
  "integration.updated",
  "invite.accepted",
  "invite.created",
  "invite.deleted",
  "invite.revoked",
  "member.added",
  "member.removed",
  "member.role_changed",
  "project.alert_settings_updated",
  "project.created",
  "project.transferred",
  "project.updated",
  "project.vault_rekeyed",
  "secret.copied",
  "secret.revealed",
  "secret.rotated",
  "secret.version_read",
  "token.created",
  "token.deleted",
  "token.revoked",
  "vault.exported",
  "vault.locked",
  "vault.pulled",
  "vault.pushed",
  "vault.resolved_read",
  "vault.unlock_failed",
  "vault.unlocked",
] as const

// Spelled out so scripts/audit-i18n-keys.mjs resolves `types.${...}` and `resources.${...}`.
const TYPE_KEYS = [
  "alert_settings_test_webhook", "api_key_created", "api_key_revoked", "api_key_updated",
  "environment_archived", "environment_created", "environment_deleted", "environment_expired",
  "environment_updated", "expiration_deleted", "expiration_set", "integration_created", "integration_deleted",
  "integration_deploy_triggered", "integration_synced_pull", "integration_synced_push", "integration_updated",
  "invite_accepted", "invite_created", "invite_deleted", "invite_revoked", "member_added", "member_removed",
  "member_role_changed", "project_alert_settings_updated", "project_created", "project_transferred",
  "project_updated",
  "project_vault_rekeyed", "secret_copied", "secret_revealed", "secret_rotated", "secret_version_read", "token_created",
  "token_deleted", "token_revoked", "vault_exported", "vault_locked", "vault_pulled", "vault_pushed",
  "vault_resolved_read", "vault_unlock_failed", "vault_unlocked",
] as const
export const RESOURCE_KEYS = [
  "project", "vault", "secret", "environment", "member", "invite", "integration", "ci_token", "api_key",
] as const

/** Names of event types and resources in the reader's language; a code this build does not know shows as is. */
export function useAuditLabels() {
  const t = useTranslations("audit")
  const locale = useLocale()

  const actionLabel = useCallback(
    (action: string) => {
      const key = TYPE_KEYS.find((item) => item === action.replace(/\./g, "_"))
      return key ? t(`types.${key}`) : action
    },
    [t]
  )
  const resourceLabel = useCallback(
    (resource: string) => {
      const key = RESOURCE_KEYS.find((item) => item === resource)
      return key ? t(`resources.${key}`) : resource
    },
    [t]
  )
  /** For a filter: every event type, in alphabetical order of the label. */
  const actionOptions = useMemo(
    () =>
      AUDIT_ACTION_CODES.map((value) => ({ value, label: actionLabel(value) })).sort((a, b) =>
        a.label.localeCompare(b.label, locale)
      ),
    [actionLabel, locale]
  )
  return { actionLabel, resourceLabel, actionOptions }
}
