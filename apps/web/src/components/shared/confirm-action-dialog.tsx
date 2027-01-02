"use client"

import { useTranslations } from "next-intl"
import { AlertTriangle } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { SecondFactorField, useSecondFactor } from "@/components/shared/second-factor"

interface ConfirmActionDialogProps {
  open: boolean
  title: string
  /** Leave out when the title already says it all. */
  description?: string
  confirmLabel?: string
  cancelLabel?: string
  destructive?: boolean
  loading?: boolean
  /**
   * The API guards this action with 2FA (deleting a secret). An account with
   * 2FA on is asked for the code, which `onConfirm` receives; `onConfirm` must
   * reject with the API's refusal so a missing or wrong code is shown here.
   */
  secondFactor?: boolean
  onConfirm: (twoFactorCode?: string) => void | Promise<void>
  onOpenChange: (open: boolean) => void
}

export function ConfirmActionDialog({ open, onOpenChange, description, ...rest }: ConfirmActionDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* Radix warns about a dialog with no description unless aria-describedby is cleared. */}
      <DialogContent className="max-w-md" showClose={false} {...(description ? {} : { "aria-describedby": undefined })}>
        {/* Mounted only while open, so the typed code and its error never outlive the dialog. */}
        <ConfirmBody description={description} onOpenChange={onOpenChange} {...rest} />
      </DialogContent>
    </Dialog>
  )
}

function ConfirmBody({
  title,
  description,
  confirmLabel,
  cancelLabel,
  destructive = false,
  loading = false,
  secondFactor = false,
  onConfirm,
  onOpenChange,
}: Omit<ConfirmActionDialogProps, "open">) {
  // Label defaults resolve per locale; callers may still pass their own.
  const t = useTranslations("account")
  const factor = useSecondFactor(secondFactor)

  async function confirm() {
    if (!factor.ready || loading) return
    await factor.run(onConfirm)
  }

  return (
    <>
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[var(--background-muted)] text-[var(--text-primary)]">
          <AlertTriangle className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <DialogHeader className="mb-0 pr-0">
            <DialogTitle>{title}</DialogTitle>
            {description && <DialogDescription className="mt-2">{description}</DialogDescription>}
          </DialogHeader>
        </div>
      </div>
      {factor.needed && (
        <div className="mt-5">
          <SecondFactorField factor={factor} disabled={loading} autoFocus onEnter={() => void confirm()} />
        </div>
      )}
      <DialogFooter>
        <Button variant="secondary" onClick={() => onOpenChange(false)} disabled={loading}>
          {cancelLabel ?? t("dialog.cancel")}
        </Button>
        <Button variant={destructive ? "danger" : "primary"} loading={loading} disabled={!factor.ready} onClick={() => void confirm()}>
          {confirmLabel ?? t("dialog.confirm")}
        </Button>
      </DialogFooter>
    </>
  )
}
