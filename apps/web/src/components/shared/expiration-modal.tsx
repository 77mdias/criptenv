"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { Clock } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ConfirmActionDialog } from "@/components/shared/confirm-action-dialog";
import type { SecretExpiration } from "@/lib/api/client";

interface ExpirationModalProps {
  secretKey: string;
  /** What is already saved, if anything. */
  expiration?: Pick<SecretExpiration, "rotation_policy" | "notify_days_before" | "rotation_days" | "expires_at">;
  onClose: () => void;
  /** May reject: the dialog stays open and says so. */
  onSave: (days: number, policy: string, notifyDays: number) => void | Promise<void>;
  onDelete: () => void;
}

const DAY_MS = 24 * 60 * 60 * 1000;

/** The cycle of an auto-rotated secret, or what is left of the deadline: saving without touching it keeps the date. */
function savedDays(expiration: ExpirationModalProps["expiration"]): number {
  if (!expiration) return 30;
  if (expiration.rotation_days) return expiration.rotation_days;
  const left = Math.round((new Date(expiration.expires_at).getTime() - Date.now()) / DAY_MS);
  return left > 0 ? left : 30;
}

export function ExpirationModal({
  secretKey,
  expiration,
  onClose,
  onSave,
  onDelete,
}: ExpirationModalProps) {
  const t = useTranslations("secrets.expiration");
  const [days, setDays] = useState(() => String(savedDays(expiration)));
  const [policy, setPolicy] = useState(expiration?.rotation_policy ?? "notify");
  const [notifyDays, setNotifyDays] = useState(String(expiration?.notify_days_before ?? 7));
  const [loading, setLoading] = useState(false);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [failed, setFailed] = useState(false);

  const handleSave = async () => {
    const d = parseInt(days);
    if (isNaN(d) || d < 1) return;
    setLoading(true);
    setFailed(false);
    try {
      await onSave(d, policy, parseInt(notifyDays) || 7);
      onClose();
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async () => {
    setLoading(true);
    setFailed(false);
    try {
      await onDelete();
      onClose();
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
        <DialogContent className="max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-[var(--accent)]" />
            <DialogTitle>{t("title")}</DialogTitle>
          </div>
          <DialogDescription>
            {t("secretLabel")}{" "}
            <span className="font-semibold text-[var(--text-primary)]">{secretKey}</span>
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono mb-1">
              {t("expiresInDays")}
            </label>
            <input
              type="number"
              min={1}
              max={365}
              value={days}
              onChange={(e) => setDays(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-[var(--border)] bg-[var(--background)] text-sm font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono mb-1">
              {t("rotationPolicy")}
            </label>
            <select
              value={policy}
              onChange={(e) => setPolicy(e.target.value)}
              className="w-full px-3 py-2 rounded-md border border-[var(--border)] bg-[var(--background)] text-sm font-mono"
            >
              <option value="manual">{t("policies.manual")}</option>
              <option value="notify">{t("policies.notify")}</option>
              <option value="auto">{t("policies.auto")}</option>
            </select>
            {policy === "auto" && (
              <p role="status" className="mt-2 text-sm text-[var(--text-secondary)]">
                {t.rich("autoNote", {
                  strong: (chunks) => <strong>{chunks}</strong>,
                  code: (chunks) => <code className="font-mono">{chunks}</code>,
                  guide: (chunks) => (
                    <Link href="/docs/guides/secret-rotation" target="_blank" className="underline">{chunks}</Link>
                  ),
                })}
              </p>
            )}
          </div>

          {policy === "notify" && (
            <div>
              <label className="block text-xs font-bold text-[var(--text-muted)] uppercase tracking-wider font-mono mb-1">
                {t("notifyBefore")}
              </label>
              <input
                type="number"
                min={1}
                max={30}
                value={notifyDays}
                onChange={(e) => setNotifyDays(e.target.value)}
                className="w-full px-3 py-2 rounded-md border border-[var(--border)] bg-[var(--background)] text-sm font-mono"
              />
            </div>
          )}
        </div>

        {failed && (
          <p role="alert" className="text-sm text-red-600">{t("failed")}</p>
        )}
        <DialogFooter className="justify-start">
          <Button onClick={handleSave} loading={loading}>
            {t("save")}
          </Button>
          {expiration && (
            <Button variant="danger" onClick={() => setConfirmDeleteOpen(true)} loading={loading}>
              {t("remove")}
            </Button>
          )}
          <Button variant="secondary" onClick={onClose}>
            {t("cancel")}
          </Button>
        </DialogFooter>
        </DialogContent>
      </Dialog>
      <ConfirmActionDialog
        open={confirmDeleteOpen}
        title={t("removeConfirmTitle")}
        description={t("removeConfirmDescription", { key: secretKey })}
        confirmLabel={t("confirmRemove")}
        destructive
        loading={loading}
        onOpenChange={setConfirmDeleteOpen}
        onConfirm={handleDelete}
      />
    </>
  );
}
