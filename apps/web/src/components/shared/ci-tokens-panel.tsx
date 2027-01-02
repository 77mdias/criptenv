"use client";

import { useEffect, useState, useCallback } from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  Key,
  Plus,
  Copy,
  Trash2,
  Shield,
  Clock,
  Check,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ciTokensApi, environmentsApi, peekCached } from "@/lib/api";
import type { CIToken, CITokenListResponse, CITokenWithPlaintext } from "@/lib/api/client";

// Keys, not copy: this is module scope, so no hook can run here.
const AVAILABLE_SCOPES = [
  { value: "read:secrets", key: "readSecrets" },
  { value: "write:secrets", key: "writeSecrets" },
  { value: "delete:secrets", key: "deleteSecrets" },
  { value: "read:audit", key: "readAudit" },
  { value: "write:integrations", key: "writeIntegrations" },
  { value: "admin:project", key: "adminProject" },
] as const;

interface CITokensPanelProps {
  projectId: string;
}

export function CITokensPanel({ projectId }: CITokensPanelProps) {
  const t = useTranslations("settings");
  const locale = useLocale();
  const cachedTokens = peekCached<CITokenListResponse>(`/api/v1/projects/${projectId}/tokens`, {
    include_revoked: "true",
  });
  const [tokens, setTokens] = useState<CIToken[]>(cachedTokens?.tokens ?? []);
  const [loading, setLoading] = useState(!cachedTokens);
  const [error, setError] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newTokenResult, setNewTokenResult] =
    useState<CITokenWithPlaintext | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);

  const fetchTokens = useCallback(async () => {
    try {
      setLoading(true);
      const data = await ciTokensApi.list(projectId, true);
      setTokens(data.tokens);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("ciTokens.loadError"));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void fetchTokens();
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, [fetchTokens]);

  const handleCopyToken = async () => {
    if (!newTokenResult) return;
    try {
      await navigator.clipboard.writeText(newTokenResult.token);
      setCopiedToken(true);
      setTimeout(() => setCopiedToken(false), 2000);
    } catch {
      // Fallback
      const textarea = document.createElement("textarea");
      textarea.value = newTokenResult.token;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
      setCopiedToken(true);
      setTimeout(() => setCopiedToken(false), 2000);
    }
  };

  const handleRevoke = async (tokenId: string) => {
    try {
      setRevokingId(tokenId);
      await ciTokensApi.revoke(projectId, tokenId);
      await fetchTokens();
      setConfirmRevokeId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("ciTokens.revokeError"));
    } finally {
      setRevokingId(null);
    }
  };

  const handleTokenCreated = (result: CITokenWithPlaintext) => {
    setNewTokenResult(result);
    setShowCreateModal(false);
    fetchTokens();
  };

  const formatDate = (dateStr: string | null) => {
    if (!dateStr) return "—";
    return new Date(dateStr).toLocaleDateString(locale, {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const isRevoked = (token: CIToken) => !!token.revoked_at;
  const isExpired = (token: CIToken) =>
    token.expires_at && new Date(token.expires_at) < new Date();

  if (loading) {
    return (
      <Card className="p-6">
        <div className="space-y-4">
          <Skeleton className="h-8 w-48" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {/* Token Revealed Modal */}
      {newTokenResult && (
        <Card className="p-6 border-green-500/50 bg-green-500/5">
          <div className="flex items-center gap-2 mb-4">
            <Check className="h-5 w-5 text-green-500" />
            <h3 className="font-semibold text-green-500">
              {t("ciTokens.created.title")}
            </h3>
          </div>
          <p className="text-sm text-[var(--text-tertiary)] font-mono mb-3">
            {t("ciTokens.created.warning")}
          </p>
          <div className="flex items-center gap-2">
            <code className="flex-1 p-3 bg-[var(--surface)] rounded-lg text-sm font-mono break-all border border-[var(--border)]">
              {newTokenResult.token}
            </code>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleCopyToken}
              icon={copiedToken ? Check : Copy}
            >
              {copiedToken ? t("ciTokens.copied") : t("ciTokens.copy")}
            </Button>
          </div>
          <div className="mt-3 flex justify-end">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setNewTokenResult(null)}
            >
              {t("ciTokens.close")}
            </Button>
          </div>
        </Card>
      )}

      {/* Header */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2">
            <Key className="h-5 w-5 text-[var(--text-muted)]" />
            <h2 className="font-semibold text-[var(--text-primary)]">
              {t("ciTokens.modal.title")}
            </h2>
          </div>
          <Button
            size="sm"
            onClick={() => setShowCreateModal(true)}
            icon={Plus}
          >
            {t("ciTokens.newToken")}
          </Button>
        </div>
        <p className="mb-4 text-xs text-[var(--text-muted)] font-mono">
          {t("ciTokens.modal.description")}
        </p>

        {error && (
          <div className="mb-4 p-3 rounded-lg border border-red-500/50 bg-red-500/5">
            <p className="text-red-500 text-sm font-mono">{error}</p>
          </div>
        )}

        {tokens.length === 0 ? (
          <div className="text-center py-8">
            <Key className="h-12 w-12 text-[var(--text-muted)] mx-auto mb-3 opacity-50" />
            <p className="text-[var(--text-tertiary)] font-mono text-sm">
              {t("ciTokens.empty.title")}
            </p>
            <p className="text-[var(--text-muted)] font-mono text-xs mt-1">
              {t("ciTokens.empty.hint")}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {tokens.map((token) => (
              <div
                key={token.id}
                className={`p-4 rounded-lg border transition-colors ${
                  isRevoked(token)
                    ? "border-red-500/20 bg-red-500/5 opacity-60"
                    : isExpired(token)
                      ? "border-yellow-500/20 bg-yellow-500/5"
                      : "border-[var(--border)] bg-[var(--surface)]"
                }`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-mono text-sm font-semibold text-[var(--text-primary)]">
                        {token.name}
                      </span>
                      {isRevoked(token) && (
                        <Badge variant="danger">{t("ciTokens.badge.revoked")}</Badge>
                      )}
                      {isExpired(token) && !isRevoked(token) && (
                        <Badge variant="warning">{t("ciTokens.badge.expired")}</Badge>
                      )}
                      {!isRevoked(token) && !isExpired(token) && (
                        <Badge variant="success">{t("ciTokens.badge.active")}</Badge>
                      )}
                    </div>

                    {token.description && (
                      <p className="text-xs text-[var(--text-tertiary)] font-mono mb-2">
                        {token.description}
                      </p>
                    )}

                    <div className="flex flex-wrap gap-1.5 mb-2">
                      {token.scopes.map((scope) => (
                        <span
                          key={scope}
                          className="inline-flex items-center px-2 py-0.5 rounded text-xs font-mono bg-[var(--accent)]/10 text-[var(--accent)]"
                        >
                          {scope}
                        </span>
                      ))}
                    </div>

                    <div className="flex items-center gap-4 text-xs text-[var(--text-muted)] font-mono">
                      {token.environment_scope && (
                        <span className="flex items-center gap-1">
                          <Shield className="h-3 w-3" />
                          {token.environment_scope}
                        </span>
                      )}
                      <span className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {t("ciTokens.lastUsed", { date: formatDate(token.last_used_at) })}
                      </span>
                      {token.expires_at && (
                        <span>{t("ciTokens.expires", { date: formatDate(token.expires_at) })}</span>
                      )}
                      <span>{t("ciTokens.createdAt", { date: formatDate(token.created_at) })}</span>
                    </div>
                  </div>

                  {!isRevoked(token) && (
                    <div className="flex items-center gap-2 ml-4">
                      {confirmRevokeId === token.id ? (
                        <div className="flex items-center gap-1">
                          <span className="text-xs text-red-500 font-mono mr-1">
                            {t("ciTokens.revokeConfirm")}
                          </span>
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() => handleRevoke(token.id)}
                            loading={revokingId === token.id}
                          >
                            {t("ciTokens.yes")}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setConfirmRevokeId(null)}
                          >
                            {t("ciTokens.no")}
                          </Button>
                        </div>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setConfirmRevokeId(token.id)}
                          icon={Trash2}
                          className="text-red-500 hover:text-red-600"
                        >
                          {t("ciTokens.revoke")}
                        </Button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Create Token Modal */}
      {showCreateModal && (
        <CreateTokenModal
          projectId={projectId}
          onClose={() => setShowCreateModal(false)}
          onCreated={handleTokenCreated}
        />
      )}
    </div>
  );
}

// ─── Create Token Modal ──────────────────────────────────────────────────────

interface CreateTokenModalProps {
  projectId: string;
  onClose: () => void;
  onCreated: (result: CITokenWithPlaintext) => void;
}

function CreateTokenModal({
  projectId,
  onClose,
  onCreated,
}: CreateTokenModalProps) {
  const t = useTranslations("settings");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>([
    "read:secrets",
  ]);
  const [environmentScope, setEnvironmentScope] = useState("");
  const [environments, setEnvironments] = useState<{ name: string; restricted: boolean }[]>([]);
  const [expiresDays, setExpiresDays] = useState<string>("");

  useEffect(() => {
    // The scope must name an existing environment: offer the list (read when the modal opens, so an
    // environment created a moment ago is there) instead of free text.
    let active = true;
    environmentsApi
      .list(projectId)
      .then((resp) => {
        if (active) {
          setEnvironments(resp.environments.map((env) => ({ name: env.name, restricted: Boolean(env.restricted) })));
        }
      })
      .catch(() => {
        if (active) setEnvironments([]);
      });
    return () => {
      active = false;
    };
  }, [projectId]);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleScope = (scope: string) => {
    setSelectedScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope],
    );
  };

  const handleCreate = async () => {
    if (!name.trim()) {
      setError(t("ciTokens.modal.nameRequired"));
      return;
    }
    if (selectedScopes.length === 0) {
      setError(t("ciTokens.modal.scopeRequired"));
      return;
    }

    try {
      setCreating(true);
      setError(null);

      const payload: {
        name: string;
        description?: string;
        scopes: string[];
        environment_scope?: string;
        expires_at?: string;
      } = {
        name: name.trim(),
        scopes: selectedScopes,
      };

      if (description.trim()) {
        payload.description = description.trim();
      }

      if (environmentScope.trim()) {
        payload.environment_scope = environmentScope.trim();
      }

      if (expiresDays && parseInt(expiresDays) > 0) {
        const expires = new Date();
        expires.setDate(expires.getDate() + parseInt(expiresDays));
        payload.expires_at = expires.toISOString();
      }

      const result = await ciTokensApi.create(projectId, payload);
      onCreated(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("ciTokens.modal.createError"));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <Card className="w-full max-w-lg mx-4 p-6 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between mb-6">
          <h3 className="font-semibold text-[var(--text-primary)]">
            {t("ciTokens.modal.title")}
          </h3>
          <Button variant="ghost" size="sm" onClick={onClose} icon={X} />
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg border border-red-500/50 bg-red-500/5">
            <p className="text-red-500 text-sm font-mono">{error}</p>
          </div>
        )}

        <div className="space-y-4">
          {/* Name */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono">
              {t("ciTokens.modal.name")}
            </label>
            <input
              type="text"
              className="flex h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] font-mono transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:ring-offset-2"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("ciTokens.modal.namePlaceholder")}
            />
          </div>

          {/* Description */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono">
              {t("ciTokens.modal.description")}
            </label>
            <input
              type="text"
              className="flex h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] font-mono transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:ring-offset-2"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t("ciTokens.modal.descriptionPlaceholder")}
            />
          </div>

          {/* Scopes */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono">
              {t("ciTokens.modal.scopes")}
            </label>
            <p className="text-xs text-[var(--text-muted)]">{t("ciTokens.modal.scopesHint")}</p>
            <div className="space-y-2">
              {AVAILABLE_SCOPES.map((scope) => (
                <label
                  key={scope.value}
                  className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                    selectedScopes.includes(scope.value)
                      ? "border-[var(--accent)] bg-[var(--accent)]/5"
                      : "border-[var(--border)] hover:border-[var(--accent)]/50"
                  } ${scope.value === "admin:project" ? "border-red-500/30" : ""}`}
                >
                  <input
                    type="checkbox"
                    checked={selectedScopes.includes(scope.value)}
                    onChange={() => toggleScope(scope.value)}
                    className="mt-0.5 rounded border-[var(--border)]"
                  />
                  <div>
                    <span className="text-sm font-mono font-medium text-[var(--text-primary)]">
                      {t(`ciTokens.scopes.${scope.key}.label`)}
                    </span>
                    <p className="text-xs text-[var(--text-muted)] font-mono">
                      {t(`ciTokens.scopes.${scope.key}.description`)}
                    </p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          {/* Environment Scope */}
          <div className="space-y-1.5">
            <label
              htmlFor="ci-token-env-scope"
              className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono"
            >
              {t("ciTokens.modal.envRestriction")}
            </label>
            <select
              id="ci-token-env-scope"
              className="flex h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text-primary)] font-mono transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:ring-offset-2"
              value={environmentScope}
              onChange={(e) => setEnvironmentScope(e.target.value)}
            >
              <option value="">{t("ciTokens.modal.allEnvironments")}</option>
              {environments.map((env) => (
                <option key={env.name} value={env.name}>
                  {env.restricted ? t("ciTokens.modal.restrictedOption", { name: env.name }) : env.name}
                </option>
              ))}
            </select>
            <p className="text-xs text-[var(--text-muted)] font-mono">
              {environmentScope === "" ? t("ciTokens.modal.envHint") : t("ciTokens.modal.envOneHint")}
            </p>
          </div>

          {/* Expiration */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono">
              {t("ciTokens.modal.expiration")}
            </label>
            <input
              type="number"
              min="1"
              className="flex h-10 w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] font-mono transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent)] focus:ring-offset-2"
              value={expiresDays}
              onChange={(e) => setExpiresDays(e.target.value)}
              placeholder={t("ciTokens.modal.expirationPlaceholder")}
            />
            {!expiresDays && <p className="text-xs text-[var(--text-secondary)]">{t("ciTokens.modal.noExpiryWarning")}</p>}
          </div>

          <p className="text-xs text-[var(--text-secondary)]">{t("ciTokens.modal.storeNotice")}</p>
        </div>

        <div className="flex justify-end gap-2 mt-6 pt-4 border-t border-[var(--border)]">
          <Button variant="ghost" onClick={onClose}>
            {t("ciTokens.modal.cancel")}
          </Button>
          <Button onClick={handleCreate} loading={creating}>
            {t("ciTokens.modal.create")}
          </Button>
        </div>
      </Card>
    </div>
  );
}
