"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { Download, Filter } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AuditTimeline } from "@/components/shared/audit-timeline";
import { auditApi, membersApi, peekCached, projectsApi } from "@/lib/api";
import type { AuditLog, AuditLogListResponse, Member } from "@/lib/api";
import { ACTIVITY_PERIODS } from "@/lib/audit/activity";
import { toAuditCsv } from "@/lib/audit/csv";
import { RESOURCE_KEYS, useAuditLabels } from "@/lib/audit/types";

const selectClass =
  "h-10 w-full rounded-lg border border-(--border) bg-(--surface) px-3 text-sm text-(--text-primary)";

/** Programmatic origins offered next to the members: their events have no person behind them. */
const ORIGINS = ["ci_session", "api_key"] as const;

export default function AuditPage() {
  const t = useTranslations("audit");
  const params = useParams();
  const projectId = params.id as string;
  const { actionOptions, resourceLabel } = useAuditLabels();
  const [action, setAction] = useState("");
  /** "", a member's user id or one of ORIGINS. */
  const [actor, setActor] = useState("");
  const [days, setDays] = useState("");
  const [members, setMembers] = useState<Member[]>([]);
  const requestRef = useRef(0);
  const [resourceType, setResourceType] = useState("");
  // Read once: the cache expires on its own, and a new value here would reload page 1 over "load more".
  const [cachedInitialLogs] = useState(() =>
    peekCached<AuditLogListResponse>(`/api/v1/projects/${projectId}/audit`, { page: 1, per_page: 20 }),
  );
  const [logs, setLogs] = useState<AuditLog[]>(cachedInitialLogs?.logs ?? []);
  const [total, setTotal] = useState(cachedInitialLogs?.total ?? 0);
  const [page, setPage] = useState(cachedInitialLogs?.page ?? 1);
  const [loading, setLoading] = useState(!cachedInitialLogs);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // How far back the owner's plan shows history. null = everything, or not known yet.
  const [retentionDays, setRetentionDays] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    projectsApi
      .plan(projectId)
      .then((plan) => !cancelled && setRetentionDays(plan.limits.audit_retention_days))
      .catch(() => undefined);
    membersApi
      .list(projectId)
      .then((data) => !cancelled && setMembers(data.members))
      .catch(() => undefined); // the other filters still work
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const loadLogs = useCallback(
    async (nextPage: number, append = false, showLoading = true) => {
      // Only the newest request may write: an older one for other filters can answer last.
      const request = ++requestRef.current;
      if (append) {
        setLoadingMore(true);
      } else if (showLoading) {
        setLoading(true);
      }
      setError(null);

      try {
        const data = await auditApi.getLogs(projectId, {
          page: nextPage,
          per_page: 20,
          action: action || undefined,
          resource_type: resourceType || undefined,
          auth_type: ORIGINS.find((origin) => origin === actor),
          actor_id: actor && !(ORIGINS as readonly string[]).includes(actor) ? actor : undefined,
          from: days ? new Date(Date.now() - Number(days) * 86_400_000).toISOString() : undefined,
        });
        if (request !== requestRef.current) return;
        setLogs((current) => (append ? [...current, ...data.logs] : data.logs));
        setTotal(data.total);
        setPage(data.page);
      } catch (err) {
        if (request === requestRef.current) setError(err instanceof Error ? err.message : t("errors.load"));
      } finally {
        if (request === requestRef.current) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [action, actor, days, projectId, resourceType, t],
  );

  useEffect(() => {
    const hasDefaultFilters = !action && !resourceType && !actor && !days;
    const timeoutId = window.setTimeout(() => {
      void loadLogs(1, false, !(hasDefaultFilters && cachedInitialLogs));
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, [action, actor, cachedInitialLogs, days, loadLogs, resourceType]);

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(logs, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `audit-${projectId}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const exportCsv = () => {
    const csv = toAuditCsv(logs, new Map());
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `audit-${projectId}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {t("page.title")}
          </h1>
          <p className="mt-1 font-mono text-sm text-(--text-tertiary)">
            {t("page.subtitle", { total })}
          </p>
          {retentionDays !== null && (
            <p className="mt-1 text-sm text-(--text-secondary)">
              {t("page.retention", { days: retentionDays })}
            </p>
          )}
        </div>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            size="sm"
            icon={Download}
            onClick={exportCsv}
            disabled={logs.length === 0}
          >
            {t("page.exportCsv")}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            icon={Download}
            onClick={exportJson}
            disabled={logs.length === 0}
          >
            {t("page.exportJson")}
          </Button>
        </div>
      </div>

      <Card className="p-4">
        <div className="mb-3 flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-(--text-muted)">
          <Filter className="h-3.5 w-3.5" />
          {t("filters.title")}
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="space-y-1.5">
            <span className="block font-mono text-xs text-(--text-muted)">
              {t("filters.action")}
            </span>
            <select
              className={selectClass}
              value={action}
              onChange={(event) => {
                setLoading(true);
                setAction(event.target.value);
              }}
            >
              <option value="">{t("filters.allActions")}</option>
              {actionOptions.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1.5">
            <span className="block font-mono text-xs text-(--text-muted)">{t("filters.actor")}</span>
            <select
              className={selectClass}
              value={actor}
              onChange={(event) => {
                setLoading(true);
                setActor(event.target.value);
              }}
            >
              <option value="">{t("filters.allActors")}</option>
              {members.map((member) => (
                <option key={member.user_id} value={member.user_id}>
                  {member.name || member.email || member.user_id}
                </option>
              ))}
              <option value="ci_session">{t("filters.ci")}</option>
              <option value="api_key">{t("filters.apiKey")}</option>
            </select>
          </label>
          <label className="space-y-1.5">
            <span className="block font-mono text-xs text-(--text-muted)">{t("filters.period")}</span>
            <select
              className={selectClass}
              value={days}
              onChange={(event) => {
                setLoading(true);
                setDays(event.target.value);
              }}
            >
              <option value="">{t("filters.allTime")}</option>
              {ACTIVITY_PERIODS.map((period) => (
                <option key={period} value={period}>
                  {t("filters.lastDays", { days: period })}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1.5">
            <span className="block font-mono text-xs text-(--text-muted)">
              {t("filters.resource")}
            </span>
            <select
              className={selectClass}
              value={resourceType}
              onChange={(event) => {
                setLoading(true);
                setResourceType(event.target.value);
              }}
            >
              <option value="">{t("filters.allResources")}</option>
              {RESOURCE_KEYS.map((item) => (
                <option key={item} value={item}>
                  {resourceLabel(item)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="mt-3 text-xs text-(--text-tertiary)">{t("page.exportNote")}</p>
      </Card>

      {error && (
        <Card className="border-red-500/50 p-4">
          <p className="font-mono text-sm text-red-600">{error}</p>
        </Card>
      )}

      <Card className="overflow-hidden p-0">
        {loading ? (
          <div className="space-y-4 p-6">
            {[1, 2, 3, 4].map((item) => (
              <div key={item} className="flex gap-4">
                <Skeleton className="h-8 w-8 rounded-full" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-48" />
                  <Skeleton className="h-3 w-64" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <AuditTimeline logs={logs} />
        )}
      </Card>

      {logs.length < total && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            loading={loadingMore}
            onClick={() => loadLogs(page + 1, true)}
          >
            {t("page.loadMore")}
          </Button>
        </div>
      )}
    </div>
  );
}
