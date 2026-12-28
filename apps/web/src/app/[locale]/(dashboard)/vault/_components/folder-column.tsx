"use client"

import type { CSSProperties } from "react"
import { useTranslations } from "next-intl"
import { Folder, FolderOpen, FolderPlus, Inbox, Layers, type LucideIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import type { DecryptedFolder } from "./folder-tree"

/** "all", "none" (no folder, or a folder that no longer exists) or a folder id. */
export type FolderSelection = "all" | "none" | string

interface Props {
  folders: DecryptedFolder[]
  counts: Record<FolderSelection, number>
  selected: FolderSelection
  onSelect: (selection: FolderSelection) => void
  onNew: () => void
  newDisabled: boolean
  usage: string | null
}

// Deeper levels stop indenting so the rail always has room for the name.
const MAX_INDENT = 4

const ROW =
  "flex h-8 shrink-0 items-center gap-2.5 rounded-md px-2.5 text-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-(--accent) md:w-full"

export function FolderColumn({ folders, counts, selected, onSelect, onNew, newDisabled, usage }: Props) {
  const t = useTranslations("vault")

  const entry = (value: FolderSelection, label: string, icon: LucideIcon, ancestors: DecryptedFolder[] = []) => {
    const active = selected === value
    const Icon = icon
    const above = ancestors.map(({ name }) => `${name} / `).join("")
    return (
      <button
        key={value}
        type="button"
        aria-pressed={active}
        aria-label={t("folders.entry", { name: above + label, count: counts[value] ?? 0 })}
        style={{ "--indent": Math.min(ancestors.length, MAX_INDENT) } as CSSProperties}
        className={cn(
          ROW,
          "md:pl-[calc(0.625rem+var(--indent)*0.875rem)]",
          active
            ? "bg-(--text-primary)/10 font-medium text-(--text-primary)"
            : "text-(--text-secondary) hover:bg-(--text-primary)/5 hover:text-(--text-primary)",
        )}
        onClick={() => onSelect(value)}
      >
        <Icon aria-hidden className={cn("h-4 w-4 shrink-0", active ? "text-(--text-primary)" : "text-(--text-muted)")} />
        <span className="truncate">
          {/* Phones have no room to indent, so the row spells out the path. */}
          {above && <span className="text-(--text-muted) md:hidden">{above}</span>}
          {label}
        </span>
        <span aria-hidden className="ml-auto pl-3 font-mono text-xs tabular-nums text-(--text-muted)">
          {counts[value] ?? 0}
        </span>
      </button>
    )
  }

  return (
    // Phones: one scrollable row above the list. md and up: the panel's left rail.
    <nav aria-label={t("folders.title")} className="border-b border-(--border) md:border-r md:border-b-0">
      <div className="space-y-2 p-3 md:sticky md:top-20 md:space-y-1 md:p-4">
        <div className="scrollbar-hide flex gap-1 overflow-x-auto pr-6 [mask-image:linear-gradient(to_right,black_85%,transparent)] md:flex-col md:overflow-visible md:pr-0 md:[mask-image:none]">
          {entry("all", t("folders.all"), Layers)}
          {entry("none", t("folders.none"), Inbox)}

          <p className="hidden px-2.5 pt-5 pb-1.5 font-mono text-[11px] font-bold uppercase tracking-wider text-(--text-muted) md:block">
            {t("folders.title")}
          </p>
          {folders.map(({ folder, name, ancestors }) =>
            entry(folder.id, name ?? t("folders.unreadable"), selected === folder.id ? FolderOpen : Folder, ancestors),
          )}

          <button
            type="button"
            disabled={newDisabled}
            onClick={onNew}
            className={cn(
              ROW,
              "border border-dashed border-(--border) text-(--text-muted) hover:border-(--text-muted) hover:text-(--text-primary) disabled:pointer-events-none disabled:opacity-50 md:mt-1",
            )}
          >
            <FolderPlus aria-hidden className="h-4 w-4 shrink-0" />
            <span className="whitespace-nowrap">{t("folders.new")}</span>
          </button>
        </div>
        {usage && <p className="px-2.5 text-xs text-(--text-muted) md:pt-2">{usage}</p>}
      </div>
    </nav>
  )
}
