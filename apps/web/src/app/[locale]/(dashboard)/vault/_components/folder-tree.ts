import type { PersonalVaultFolder } from "@/lib/api/personal-vault"

export interface DecryptedFolder {
  folder: PersonalVaultFolder
  /** null = the envelope does not decrypt (corrupt or tampered). */
  name: string | null
  /** The folders above it, outermost first; empty at the top level. */
  ancestors: DecryptedFolder[]
}

interface FolderRow {
  folder: PersonalVaultFolder
  name: string | null
  parentId?: string
}

/**
 * Parents before their children, alphabetical within each level, unreadable folders last.
 * A folder whose parent was deleted or does not decrypt sits at the top level.
 */
export function buildFolderTree(rows: FolderRow[]): DecryptedFolder[] {
  const sorted = [...rows].sort((a, b) => (a.name === null ? 1 : b.name === null ? -1 : a.name.localeCompare(b.name)))
  const readable = new Set(rows.filter(({ name }) => name !== null).map(({ folder }) => folder.id))
  const seen = new Set<string>()
  const tree: DecryptedFolder[] = []

  const visit = ({ folder, name }: FolderRow, ancestors: DecryptedFolder[]) => {
    if (seen.has(folder.id)) return
    seen.add(folder.id)
    const node = { folder, name, ancestors }
    tree.push(node)
    for (const row of sorted) if (row.parentId === folder.id) visit(row, [...ancestors, node])
  }

  for (const row of sorted) if (!row.parentId || !readable.has(row.parentId)) visit(row, [])
  // The server cannot see the tree, so two tabs can save A inside B and B inside A.
  // Such a loop has no top: show what is left at the top level instead of losing it.
  for (const row of sorted) visit(row, [])
  return tree
}

/** "Trabalho / Clientes", or null for an unreadable folder. */
export function folderPath({ name, ancestors }: DecryptedFolder): string | null {
  return name === null ? null : [...ancestors.map((above) => above.name), name].join(" / ")
}
