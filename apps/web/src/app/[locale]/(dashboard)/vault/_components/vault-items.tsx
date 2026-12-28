"use client"

import { useEffect, useMemo, useState } from "react"
import { useTranslations } from "next-intl"
import { CreditCard, Folder, IdCard, KeyRound, Lock, Pencil, Plus, Search, Settings, ShieldAlert, ShieldCheck, SquareTerminal, StickyNote, Trash2, type LucideIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { ConfirmActionDialog } from "@/components/shared/confirm-action-dialog"
import { EmptyState } from "@/components/shared/empty-state"
import {
  deletePersonalVaultFolder,
  deletePersonalVaultItem,
  listPersonalVaultFolders,
  listPersonalVaultItems,
  type PersonalVaultConfig,
  type PersonalVaultItem,
} from "@/lib/api/personal-vault"
import { ApiError, twoFactorRefusal } from "@/lib/api/client"
import { meApi, type Plan } from "@/lib/api/me"
import { decryptFolder, decryptSummary, type ItemSummary } from "@/lib/personal-vault/crypto"
import { FolderColumn, type FolderSelection } from "./folder-column"
import { FolderDialog } from "./folder-dialog"
import { buildFolderTree, folderPath, type DecryptedFolder } from "./folder-tree"
import { MoveItemDialog } from "./move-item-dialog"
import { ProtectedRevealDialog } from "./protected-reveal-dialog"
import { VaultItemDialog } from "./vault-item-dialog"
import { VaultSettingsDialog } from "./vault-settings-dialog"
import { usePersonalVaultSession } from "./vault-session"
import { SiteIcon } from "./site-icon"
import { ItemActions } from "./item-actions"
import { readSiteIconsSetting, writeSiteIconsSetting } from "@/lib/personal-vault/site-icons"
import { UpgradeLink } from "@/components/shared/upgrade-link"
import { toast } from "@/stores/toast"
import { cn } from "@/lib/utils"

export interface DecryptedEntry {
  item: PersonalVaultItem
  summary: ItemSummary
}

interface Props {
  vaultKey: CryptoKey
  config: PersonalVaultConfig
  onConfigChange: (config: PersonalVaultConfig) => void
}

const FILTERS = [
  { value: "all", label: "items.filterAll" },
  { value: "login", label: "items.filterLogin" },
  { value: "note", label: "items.filterNote" },
  { value: "card", label: "items.filterCard" },
  { value: "identity", label: "items.filterIdentity" },
  { value: "ssh", label: "items.filterSsh" },
] as const
type Filter = (typeof FILTERS)[number]["value"]

const TYPE_ICONS: Record<ItemSummary["type"], LucideIcon> = {
  login: KeyRound,
  note: StickyNote,
  card: CreditCard,
  identity: IdCard,
  ssh: SquareTerminal,
}

export function VaultItems({ vaultKey, config, onConfigChange }: Props) {
  const t = useTranslations("vault")
  const { lock } = usePersonalVaultSession()
  const [entries, setEntries] = useState<DecryptedEntry[] | null>(null)
  // Items whose envelopes do not decrypt (corrupt or tampered): listed apart, delete-only.
  const [unreadable, setUnreadable] = useState<PersonalVaultItem[]>([])
  const [reloadToken, setReloadToken] = useState(0)
  const [query, setQuery] = useState("")
  const [filter, setFilter] = useState<Filter>("all")
  const [folders, setFolders] = useState<DecryptedFolder[]>([])
  const [selected, setSelected] = useState<FolderSelection>("all")
  const [folderDialog, setFolderDialog] = useState<DecryptedFolder | null | undefined>(undefined)
  // null = unknown (not loaded or failed): no usage shown and nothing disabled; the API still enforces limits.
  const [plan, setPlan] = useState<Plan | null>(null)
  // A 402 from the server: the limit is reached even if the plan above is unknown or stale.
  const [limitHit, setLimitHit] = useState<"items" | "folders" | null>(null)
  // Folders failing to load must not hide the items (e.g. a web deployed before its API).
  const [foldersFailed, setFoldersFailed] = useState(false)
  const [revealing, setRevealing] = useState<DecryptedEntry | null>(null)
  const [editing, setEditing] = useState<DecryptedEntry | null | undefined>(undefined)
  const [moving, setMoving] = useState<DecryptedEntry | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  // The list only renders after unlock, in the browser, so reading storage here cannot mismatch SSR.
  const [siteIcons, setSiteIcons] = useState(readSiteIconsSetting)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  // The deletion waiting for a yes in the confirm dialog. `run` only rejects with a 2FA refusal, which the dialog shows.
  const [confirming, setConfirming] = useState<{
    title: string
    description: string
    secondFactor?: boolean
    run: (twoFactorCode?: string) => Promise<void>
  } | null>(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      listPersonalVaultItems(),
      listPersonalVaultFolders().then(
        (rows) => ({ rows, failed: false }),
        () => ({ rows: [], failed: true }),
      ),
    ])
      .then(async ([items, { rows: folderRows, failed }]) => {
        const [results, opened] = await Promise.all([
          Promise.allSettled(items.map((item) => decryptSummary(item.id, item.summary, vaultKey))),
          Promise.allSettled(folderRows.map((f) => decryptFolder(f.id, f.name, vaultKey))),
        ])
        if (cancelled) return
        setEntries(results.flatMap((r, i) => (r.status === "fulfilled" ? [{ item: items[i], summary: r.value }] : [])))
        setUnreadable(items.filter((_, i) => results[i].status === "rejected"))
        setFoldersFailed(failed)
        setFolders(
          buildFolderTree(
            folderRows.map((folder, i) => {
              const result = opened[i]
              return result.status === "fulfilled" ? { folder, ...result.value } : { folder, name: null }
            }),
          ),
        )
      })
      .catch(() => {
        if (!cancelled) setError(t("errors.load"))
      })
    return () => {
      cancelled = true
    }
  }, [vaultKey, reloadToken, t])

  useEffect(() => {
    let cancelled = false
    meApi
      .plan()
      .then((value) => !cancelled && setPlan(value))
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  const folderIds = useMemo(() => new Set(folders.map(({ folder }) => folder.id)), [folders])
  // An item pointing at a folder that no longer exists belongs to "none".
  const folderOf = useMemo(
    () => (summary: ItemSummary): FolderSelection =>
      summary.folderId && folderIds.has(summary.folderId) ? summary.folderId : "none",
    [folderIds],
  )
  const folderPaths = useMemo(() => new Map(folders.map((entry) => [entry.folder.id, folderPath(entry)])), [folders])
  // A selected folder deleted elsewhere falls back to "all".
  const current: FolderSelection = selected === "all" || selected === "none" || folderIds.has(selected) ? selected : "all"
  const currentFolder = folders.find(({ folder }) => folder.id === current)
  // Where a new item or folder starts; an unreadable folder takes neither.
  const defaultFolderId = currentFolder?.name != null ? current : undefined

  const counts = useMemo(() => {
    const result: Record<FolderSelection, number> = { all: entries?.length ?? 0, none: 0 }
    for (const { summary } of entries ?? []) {
      const key = folderOf(summary)
      result[key] = (result[key] ?? 0) + 1
    }
    return result
  }, [entries, folderOf])

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return (entries ?? []).filter(({ summary }) => {
      if (current !== "all" && folderOf(summary) !== current) return false
      if (filter !== "all" && summary.type !== filter) return false
      if (!needle) return true
      return [summary.title, summary.username, summary.url].some((value) => value?.toLowerCase().includes(needle))
    })
  }, [entries, query, filter, current, folderOf])

  const itemLimit = plan?.limits.personal_vault_items ?? null
  const folderLimit = plan?.limits.personal_vault_folders ?? null
  const itemCount = (entries?.length ?? 0) + unreadable.length
  const itemsFull = entries !== null && itemLimit !== null && itemCount >= itemLimit
  const foldersFull = folderLimit !== null && folders.length >= folderLimit
  const folderUsage = plan
    ? folderLimit === null
      ? t("folders.usageUnlimited", { used: folders.length })
      : t("folders.usage", { used: folders.length, max: folderLimit })
    : null
  const itemUsage =
    plan && entries
      ? itemLimit === null
        ? t("items.usageUnlimited", { used: itemCount })
        : t("items.usage", { used: itemCount, max: itemLimit })
      : null
  const currentLabel =
    current === "all" ? t("folders.all") : current === "none" ? t("folders.none") : (folderPaths.get(current) ?? t("folders.unreadable"))

  const reload = () => setReloadToken((n) => n + 1)

  function handleDelete(itemId: string, title: string) {
    setConfirming({
      title: t("items.deleteTitle"),
      description: t("items.deleteConfirm", { title }),
      secondFactor: true,
      run: async (twoFactorCode) => {
        try {
          await deletePersonalVaultItem(itemId, twoFactorCode)
          setLimitHit(null)
          reload()
        } catch (err) {
          if (twoFactorRefusal(err)) throw err
          // Already deleted in another tab: the goal is met, just refresh the list.
          if (err instanceof ApiError && err.status === 404) reload()
          else setError(t("errors.save"))
        }
      },
    })
  }

  function handleDeleteFolder(target: DecryptedFolder) {
    setConfirming({
      title: t("folders.deleteTitle"),
      description: t("folders.deleteConfirm", { name: folderPath(target) ?? t("folders.unreadable") }),
      run: async () => {
        try {
          // Only the folder row goes: its items fall under "none" and its subfolders to the top level on their own.
          await deletePersonalVaultFolder(target.folder.id)
          setSelected("all")
          setLimitHit(null)
          reload()
        } catch (err) {
          if (err instanceof ApiError && err.status === 404) reload()
          else setError(t("errors.save"))
        }
      },
    })
  }

  function copy(value: string) {
    void navigator.clipboard?.writeText(value).then(() => toast(t("items.copied")))
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" icon={Plus} disabled={itemsFull} onClick={() => setEditing(null)}>
          {t("items.new")}
        </Button>
        {itemUsage && <span className="text-xs text-(--text-muted)">{itemUsage}</span>}
        <div className="ml-auto flex gap-2">
          <Button type="button" variant="ghost" icon={Settings} onClick={() => setSettingsOpen(true)}>
            {t("items.settings")}
          </Button>
          <Button type="button" variant="secondary" icon={Lock} onClick={lock}>
            {t("items.lock")}
          </Button>
        </div>
      </div>

      {/* shortcut: the notices name the free plan because it is the only plan with limits; use the plan's name once paid plans exist */}
      {(itemsFull || limitHit === "items") && <p role="status" className="text-sm text-(--text-secondary)">{t("items.limitReached")}</p>}
      {foldersFailed && <p role="status" className="text-sm text-(--text-secondary)">{t("folders.loadError")}</p>}
      {(foldersFull || limitHit === "folders") && (
        <p role="status" className="text-sm text-(--text-secondary)">{t("folders.limitReached")}</p>
      )}
      {(itemsFull || foldersFull || limitHit) && <UpgradeLink plan={plan} />}

      {/* overflow-clip, not hidden: hidden would make a scroll container and break the rail's sticky. */}
      <div className="overflow-clip rounded-xl border border-(--border) bg-(--surface) md:grid md:min-h-[calc(100vh-16rem)] md:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[17rem_minmax(0,1fr)]">
        <FolderColumn
          folders={folders}
          counts={counts}
          selected={current}
          onSelect={setSelected}
          onNew={() => setFolderDialog(null)}
          newDisabled={foldersFull}
          usage={folderUsage}
        />
        <section aria-labelledby="vault-current-view" className="min-w-0">
          <div className="space-y-4 border-b border-(--border) p-4 md:p-5">
            <div className="flex min-h-8 items-center gap-2">
              <h2 id="vault-current-view" className="truncate text-base font-semibold">{currentLabel}</h2>
              {entries && (
                <span className="shrink-0 rounded-md bg-(--text-primary)/5 px-1.5 py-0.5 font-mono text-xs tabular-nums text-(--text-muted)">
                  {visible.length}
                </span>
              )}
              <div className="ml-auto flex gap-0.5">
                {currentFolder && currentFolder.name !== null && (
                  <Button type="button" size="icon" variant="ghost" className="h-8 w-8 rounded-md text-(--text-muted) hover:text-(--text-primary)" aria-label={t("folders.rename", { name: currentLabel })} onClick={() => setFolderDialog(currentFolder)}>
                    <Pencil aria-hidden className="h-4 w-4" />
                  </Button>
                )}
                {currentFolder && (
                  <Button type="button" size="icon" variant="ghost" className="h-8 w-8 rounded-md text-(--text-muted) hover:text-red-600" aria-label={t("folders.delete", { name: currentLabel })} onClick={() => handleDeleteFolder(currentFolder)}>
                    <Trash2 aria-hidden className="h-4 w-4" />
                  </Button>
                )}
              </div>
            </div>

            <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
              <div className="lg:max-w-sm lg:flex-1">
                <Input
                  icon={Search}
                  type="search"
                  aria-label={t("items.search")}
                  placeholder={t("items.search")}
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </div>
              <div className="scrollbar-hide -mx-1 overflow-x-auto px-1 pr-6 [mask-image:linear-gradient(to_right,black_85%,transparent)] lg:ml-auto lg:pr-1 lg:[mask-image:none]">
                <div role="group" className="inline-flex gap-0.5 rounded-lg border border-(--border) p-0.5">
                  {FILTERS.map(({ value, label }) => (
                    <button
                      key={value}
                      type="button"
                      aria-pressed={filter === value}
                      onClick={() => setFilter(value)}
                      className={cn(
                        "h-7 whitespace-nowrap rounded-md px-3 text-xs font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-(--accent)",
                        filter === value
                          ? "bg-(--text-primary)/10 text-(--text-primary)"
                          : "text-(--text-muted) hover:text-(--text-primary)",
                      )}
                    >
                      {t(label)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {error && <p role="alert" className="px-4 pt-4 text-sm text-red-600 md:px-5">{error}</p>}
          {notice && <p role="status" className="px-4 pt-4 text-sm text-(--text-secondary) md:px-5">{notice}</p>}
          {!entries && !error && (
            <div className="p-4 md:p-5">
              <Skeleton className="h-24 w-full" />
            </div>
          )}
          {entries?.length === 0 && unreadable.length === 0 && (
            <div className="p-4 md:p-5">
              <EmptyState icon={KeyRound} title={t("items.empty")} description={t("items.emptyDescription")} />
            </div>
          )}
          {entries && entries.length > 0 && visible.length === 0 && (query.trim() || filter !== "all" || current !== "all") && (
            <p className="px-4 py-10 text-center text-sm text-(--text-muted) md:px-5">{t("items.noResults")}</p>
          )}
          {visible.length > 0 && (
            <ul className="divide-y divide-(--border)">
              {visible.map((entry) => {
                const { item, summary } = entry
                const folderId = folderOf(summary)
                // Only the "all" view mixes folders, so only there does the row say where it lives.
                const folderTag = current === "all" && folderId !== "none" ? (folderPaths.get(folderId) ?? t("folders.unreadable")) : null
                return (
                  <li key={item.id} className="flex items-center gap-3 px-4 py-2.5 transition-colors hover:bg-(--text-primary)/[0.03] md:px-5">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-(--border) bg-(--background-subtle)">
                      <SiteIcon url={summary.url} enabled={siteIcons} fallback={TYPE_ICONS[summary.type]} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-1.5 text-sm font-medium">
                        <span className="truncate">{summary.title}</span>
                        {item.protected && (
                          <ShieldCheck role="img" aria-label={t("items.protected")} className="h-3.5 w-3.5 shrink-0 text-(--accent)" />
                        )}
                      </p>
                      {summary.username && <p className="truncate text-xs text-(--text-muted)">{summary.username}</p>}
                    </div>
                    {folderTag && (
                      <span className="hidden max-w-44 shrink-0 items-center gap-1.5 rounded-md border border-(--border) px-2 py-1 text-xs text-(--text-muted) lg:inline-flex">
                        <Folder aria-hidden className="h-3 w-3 shrink-0" />
                        <span className="truncate">{folderTag}</span>
                      </span>
                    )}
                    <ItemActions
                      title={summary.title}
                      username={summary.username}
                      onCopyUsername={() => copy(summary.username!)}
                      onReveal={() => setRevealing(entry)}
                      onMove={() => setMoving(entry)}
                      onEdit={() => setEditing(entry)}
                      onDelete={() => handleDelete(item.id, summary.title)}
                    />
                  </li>
                )
              })}
            </ul>
          )}

          {unreadable.length > 0 && !query.trim() && filter === "all" && current === "all" && (
            <ul className="divide-y divide-(--border) border-t border-dashed border-(--border)">
              {unreadable.map((item) => (
                <li key={item.id} className="flex items-center gap-3 px-4 py-2.5 md:px-5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-dashed border-(--border)">
                    <ShieldAlert aria-hidden className="h-4 w-4 text-red-600" />
                  </span>
                  <p className="min-w-0 flex-1 truncate text-sm text-(--text-muted)">{t("items.unreadable")}</p>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="h-8 w-8 rounded-md text-(--text-muted) hover:text-red-600"
                    aria-label={t("items.delete", { title: t("items.unreadable") })}
                    onClick={() => handleDelete(item.id, t("items.unreadable"))}
                  >
                    <Trash2 aria-hidden className="h-4 w-4" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <FolderDialog
        folder={folderDialog}
        folders={folders}
        defaultParentId={defaultFolderId}
        vaultKey={vaultKey}
        onClose={() => setFolderDialog(undefined)}
        onSaved={() => {
          setFolderDialog(undefined)
          setNotice(null)
          setLimitHit(null)
          reload()
        }}
        onStale={() => {
          setFolderDialog(undefined)
          setNotice(t("folderDialog.conflict"))
          reload()
        }}
        onLimit={() => {
          setFolderDialog(undefined)
          setLimitHit("folders")
          reload()
        }}
      />
      <ProtectedRevealDialog entry={revealing} config={config} vaultKey={vaultKey} onClose={() => setRevealing(null)} />
      <VaultItemDialog
        entry={editing}
        config={config}
        vaultKey={vaultKey}
        onClose={() => setEditing(undefined)}
        onSaved={() => {
          setEditing(undefined)
          setNotice(null)
          setLimitHit(null)
          reload()
        }}
        onStale={(reason) => {
          setEditing(undefined)
          setNotice(reason === "deleted" ? t("itemDialog.deleted") : t("itemDialog.conflict"))
          reload()
        }}
        folders={folders}
        defaultFolderId={defaultFolderId}
        onLimit={() => {
          setEditing(undefined)
          setLimitHit("items")
          reload()
        }}
      />
      <MoveItemDialog
        entry={moving}
        folders={folders}
        vaultKey={vaultKey}
        onClose={() => setMoving(null)}
        onSaved={() => {
          setMoving(null)
          setNotice(null)
          reload()
        }}
        onStale={(reason) => {
          setMoving(null)
          setNotice(reason === "deleted" ? t("itemDialog.deleted") : t("itemDialog.conflict"))
          reload()
        }}
      />
      <ConfirmActionDialog
        open={confirming !== null}
        title={confirming?.title ?? ""}
        description={confirming?.description}
        confirmLabel={t("items.menu.delete")}
        destructive
        secondFactor={confirming?.secondFactor}
        loading={deleting}
        onOpenChange={(open) => !open && !deleting && setConfirming(null)}
        onConfirm={async (twoFactorCode) => {
          if (!confirming) return
          setDeleting(true)
          try {
            await confirming.run(twoFactorCode)
            setConfirming(null)
          } finally {
            setDeleting(false)
          }
        }}
      />
      <VaultSettingsDialog
        open={settingsOpen}
        config={config}
        vaultKey={vaultKey}
        onClose={() => setSettingsOpen(false)}
        onConfigChange={onConfigChange}
        siteIcons={siteIcons}
        onSiteIconsChange={(on) => {
          writeSiteIconsSetting(on)
          setSiteIcons(on)
        }}
      />
    </div>
  )
}
