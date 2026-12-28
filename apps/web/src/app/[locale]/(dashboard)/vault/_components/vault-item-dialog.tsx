"use client"

import { useEffect, useRef, useState, type FormEvent } from "react"
import { useTranslations } from "next-intl"
import { Eye, EyeOff } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input, type InputProps } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { ApiError } from "@/lib/api/client"
import { CryptoError } from "@/lib/crypto"
import {
  createPersonalVaultItem,
  isPlanLimitError,
  updatePersonalVaultItem,
  type PersonalVaultConfig,
} from "@/lib/api/personal-vault"
import {
  decryptItem,
  encryptItem,
  unlockProtectedKey,
  type ItemType,
  type PersonalVaultItemPlain,
} from "@/lib/personal-vault/crypto"
import type { DecryptedEntry } from "./vault-items"
import { folderPath, type DecryptedFolder } from "./folder-tree"

interface Props {
  /** `undefined` = closed, `null` = new item, an entry = edit it */
  entry: DecryptedEntry | null | undefined
  config: PersonalVaultConfig
  vaultKey: CryptoKey
  onClose: () => void
  onSaved: () => void
  /** The item changed or was deleted elsewhere: the list must reload, never retry. */
  onStale: (reason: "changed" | "deleted") => void
  folders: DecryptedFolder[]
  /** Folder a new item starts in (the one selected in the list). */
  defaultFolderId?: string
  /** The plan's item limit was reached. */
  onLimit: () => void
}

export function VaultItemDialog({ entry, ...rest }: Props) {
  return (
    <Dialog open={entry !== undefined} onOpenChange={(open) => !open && rest.onClose()}>
      <DialogContent className="max-w-lg">
        {entry !== undefined && <ItemForm key={entry?.item.id ?? "new"} entry={entry} {...rest} />}
      </DialogContent>
    </Dialog>
  )
}

export const ITEM_TYPES = ["login", "note", "card", "identity", "ssh"] as const satisfies readonly ItemType[]

type FieldKey = (typeof FIELD_KEYS)[number]

/** Per type, the fields after title and URL; `secret` hides the input behind an eye button, `multiline` uses a textarea. */
export const ITEM_FIELDS: Record<ItemType, readonly { key: FieldKey; kind?: "secret" | "multiline" }[]> = {
  login: [{ key: "username" }, { key: "password", kind: "secret" }, { key: "notes", kind: "multiline" }],
  note: [{ key: "content", kind: "multiline" }],
  card: [
    { key: "cardholder" },
    { key: "number", kind: "secret" },
    { key: "expiry" },
    { key: "cvv", kind: "secret" },
    { key: "notes", kind: "multiline" },
  ],
  identity: [
    { key: "fullName" },
    { key: "email" },
    { key: "phone" },
    { key: "document" },
    { key: "address", kind: "multiline" },
    { key: "notes", kind: "multiline" },
  ],
  ssh: [
    { key: "privateKey", kind: "multiline" },
    { key: "publicKey", kind: "multiline" },
    { key: "passphrase", kind: "secret" },
    { key: "notes", kind: "multiline" },
  ],
}

// Literal list so the i18n auditor can resolve `itemDialog.${key}` labels.
export const FIELD_KEYS = [
  "username", "password", "notes", "content", "cardholder", "number", "expiry", "cvv",
  "fullName", "email", "phone", "document", "address", "privateKey", "publicKey", "passphrase",
] as const

/** Label of a type-specific field (lives here so the auditor sees FIELD_KEYS). */
export function useFieldLabel() {
  const t = useTranslations("vault")
  return (key: FieldKey) => t(`itemDialog.${key}`)
}

const emptyForm = {
  type: "login" as ItemType,
  title: "",
  url: "",
  folderId: "",
  ...(Object.fromEntries(FIELD_KEYS.map((key) => [key, ""])) as Record<(typeof FIELD_KEYS)[number], string>),
}

const textareaClass =
  "flex min-h-20 w-full rounded-lg border border-(--border) bg-(--surface) px-3 py-2 text-base md:text-sm text-(--text-primary) focus:outline-none focus:ring-2 focus:ring-(--accent) focus:ring-offset-2"
const labelClass = "block text-xs font-bold text-(--text-muted) uppercase tracking-wider font-mono"

/** "" = no folder. Unreadable folders are not offered. */
export function FolderSelect({ id, label, noneLabel, folders, value, onChange }: {
  id: string
  label: string
  /** Names the "" option; "no folder" when omitted. */
  noneLabel?: string
  folders: DecryptedFolder[]
  value: string
  onChange: (value: string) => void
}) {
  const t = useTranslations("vault")
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <Select
        id={id}
        value={value}
        onValueChange={onChange}
        options={[
          { value: "", label: noneLabel ?? t("folders.none") },
          ...folders.flatMap((entry) => {
            const path = folderPath(entry)
            return path === null ? [] : [{ value: entry.folder.id, label: path }]
          }),
        ]}
      />
    </div>
  )
}

/** Secret field, hidden until the eye button is pressed; hidden again whenever the dialog reopens. */
function SecretInput({ label, ...props }: InputProps & { label: string }) {
  const t = useTranslations("vault")
  const [shown, setShown] = useState(false)
  return (
    <Input
      {...props}
      label={label}
      type={shown ? "text" : "password"}
      autoComplete="new-password"
      spellCheck={false}
      suffix={
        <button
          type="button"
          onClick={() => setShown((current) => !current)}
          aria-label={shown ? t("itemDialog.hideField", { field: label }) : t("itemDialog.showField", { field: label })}
          className="-m-2 flex p-2 text-(--text-muted) hover:text-(--text-primary)"
        >
          {shown ? <EyeOff aria-hidden className="h-4 w-4" /> : <Eye aria-hidden className="h-4 w-4" />}
        </button>
      }
    />
  )
}

function ItemForm({
  entry,
  config,
  vaultKey,
  onSaved,
  onStale,
  folders,
  defaultFolderId,
  onLimit,
}: Omit<Props, "entry"> & { entry: DecryptedEntry | null }) {
  const t = useTranslations("vault")
  const fieldLabel = useFieldLabel()
  // An edit gets its folder from the decrypted item (fill); a new item starts in the selected folder.
  const [form, setForm] = useState({ ...emptyForm, folderId: entry ? "" : (defaultFolderId ?? "") })
  const [isProtected, setIsProtected] = useState(entry?.item.protected ?? false)
  // Editing a protected item starts locked: its body needs the extra password first.
  const [locked, setLocked] = useState(entry?.item.protected ?? false)
  const [extra, setExtra] = useState("")
  // The protected key is kept only while this dialog is open (unmounted on close).
  const protectedKey = useRef<CryptoKey | null>(null)
  const [hasProtectedKey, setHasProtectedKey] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // An edit must not save until the current item is decrypted, or blank fields would overwrite it.
  const [loaded, setLoaded] = useState(!entry)
  // Ids are minted here so the envelopes can be bound to them (AES-GCM AAD) before upload.
  const [itemId] = useState(() => entry?.item.id ?? crypto.randomUUID())

  function fill(plain: PersonalVaultItemPlain) {
    setForm({ ...emptyForm, ...plain })
    setLoaded(true)
  }

  useEffect(() => {
    if (!entry || entry.item.protected) return
    let cancelled = false
    decryptItem(entry.item, vaultKey, vaultKey)
      .then((plain) => {
        if (!cancelled) fill(plain)
      })
      .catch(() => {
        if (!cancelled) setError(t("errors.load"))
      })
    return () => {
      cancelled = true
    }
  }, [entry, vaultKey, t])

  async function withProtectedKey(): Promise<CryptoKey> {
    if (protectedKey.current) return protectedKey.current
    protectedKey.current = await unlockProtectedKey(config, vaultKey, extra)
    setHasProtectedKey(true)
    setExtra("")
    return protectedKey.current
  }

  function report(err: unknown) {
    setError(err instanceof CryptoError && err.code === "WRONG_PASSWORD" ? t("itemDialog.wrongExtra") : t("errors.save"))
  }

  async function handleUnlock(event: FormEvent) {
    event.preventDefault()
    if (!entry) return
    setBusy(true)
    setError(null)
    try {
      fill(await decryptItem(entry.item, vaultKey, await withProtectedKey()))
      setLocked(false)
    } catch (err) {
      report(err)
    } finally {
      setBusy(false)
    }
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault()
    if (!loaded) return
    if (!form.title.trim()) {
      setError(t("itemDialog.titleRequired"))
      return
    }
    setBusy(true)
    setError(null)
    const folder = form.folderId ? { folderId: form.folderId } : {}
    const plain = {
      type: form.type,
      title: form.title,
      url: form.url,
      ...Object.fromEntries(ITEM_FIELDS[form.type].map(({ key }) => [key, form[key]])),
      ...folder,
    } as PersonalVaultItemPlain
    // True once this save targets a copy that already exists on the server.
    let existing = entry !== null
    try {
      const encrypted = await encryptItem(itemId, plain, vaultKey, isProtected ? await withProtectedKey() : null)
      if (entry) {
        await updatePersonalVaultItem(entry.item.id, encrypted, entry.item.version)
      } else {
        try {
          await createPersonalVaultItem(encrypted)
        } catch (err) {
          if (!(err instanceof ApiError && err.status === 409 && err.message === "Item id already exists")) throw err
          // An earlier save of this new item landed but its response was lost. Apply the
          // latest edits on top of it; a brand-new item can only be at version 1.
          existing = true
          await updatePersonalVaultItem(itemId, encrypted, 1)
        }
      }
      onSaved()
    } catch (err) {
      // Never retry: the other tab's version (or deletion) wins and the list reloads.
      if (isPlanLimitError(err)) onLimit()
      else if (existing && err instanceof ApiError && err.status === 409) onStale("changed")
      else if (existing && err instanceof ApiError && err.status === 404) onStale("deleted")
      else report(err)
      setBusy(false)
    }
  }

  const set = (key: keyof typeof emptyForm) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }))

  const typeLabels: Record<ItemType, string> = {
    login: t("itemDialog.typeLogin"),
    note: t("itemDialog.typeNote"),
    card: t("itemDialog.typeCard"),
    identity: t("itemDialog.typeIdentity"),
    ssh: t("itemDialog.typeSsh"),
  }

  const extraInput = (
    <Input
      label={t("passwords.extra")}
      type="password"
      autoComplete="off"
      value={extra}
      onChange={(event) => setExtra(event.target.value)}
    />
  )

  return (
    <>
      <DialogHeader>
        <DialogTitle>{entry ? t("itemDialog.editTitle") : t("itemDialog.newTitle")}</DialogTitle>
        {locked && <DialogDescription>{t("itemDialog.unlockDescription")}</DialogDescription>}
      </DialogHeader>
      {locked ? (
        <form onSubmit={handleUnlock} className="space-y-4" noValidate>
          {extraInput}
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <Button type="submit" loading={busy} disabled={!extra}>
            {t("itemDialog.unlock")}
          </Button>
        </form>
      ) : (
        <form onSubmit={handleSave} className="space-y-4" noValidate>
          {!entry && (
            <div className="space-y-1.5">
              <label htmlFor="vault-item-type" className={labelClass}>
                {t("itemDialog.type")}
              </label>
              <Select
                id="vault-item-type"
                value={form.type}
                onValueChange={(type) => setForm((current) => ({ ...current, type: type as typeof emptyForm.type }))}
                options={ITEM_TYPES.map((type) => ({ value: type, label: typeLabels[type] }))}
              />
            </div>
          )}
          <Input label={t("itemDialog.title")} value={form.title} onChange={set("title")} autoFocus />
          <Input label={t("itemDialog.url")} type="url" value={form.url} onChange={set("url")} />
          {ITEM_FIELDS[form.type].map(({ key, kind }) =>
            kind === "multiline" ? (
              <div key={key} className="space-y-1.5">
                <label htmlFor={`vault-item-${key}`} className={labelClass}>
                  {fieldLabel(key)}
                </label>
                <textarea
                  id={`vault-item-${key}`}
                  className={textareaClass + (key === "content" ? " min-h-32" : "") + (key.endsWith("Key") ? " min-h-32 font-mono" : "")}
                  spellCheck={!key.endsWith("Key")}
                  value={form[key]}
                  onChange={set(key)}
                />
              </div>
            ) : kind === "secret" ? (
              <SecretInput key={key} label={fieldLabel(key)} value={form[key]} onChange={set(key)} />
            ) : (
              <Input
                key={key}
                label={fieldLabel(key)}
                type={key === "email" ? "email" : "text"}
                autoComplete="off"
                value={form[key]}
                onChange={set(key)}
              />
            ),
          )}
          <FolderSelect
            id="vault-item-folder"
            label={t("itemDialog.folder")}
            folders={folders}
            value={form.folderId}
            onChange={(folderId) => setForm((current) => ({ ...current, folderId }))}
          />
          <div className="space-y-2">
            <Checkbox checked={isProtected} onChange={(event) => setIsProtected(event.target.checked)}>
              {t("itemDialog.protected")}
            </Checkbox>
            <p className="text-xs text-(--text-muted)">{t("itemDialog.protectedHelp")}</p>
            {isProtected && !hasProtectedKey && extraInput}
          </div>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <DialogFooter>
            <Button type="submit" loading={busy} disabled={!loaded || (isProtected && !hasProtectedKey && !extra)}>
              {t("itemDialog.save")}
            </Button>
          </DialogFooter>
        </form>
      )}
    </>
  )
}
