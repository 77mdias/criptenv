"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { Eye, EyeOff } from "lucide-react"
import { Input, type InputProps } from "./input"

/** Input for a password or token: hidden as it is typed, with a button to show it. */
export const PasswordInput = React.forwardRef<HTMLInputElement, Omit<InputProps, "type" | "suffix">>(
  function PasswordInput({ label = "", ...props }, ref) {
    const t = useTranslations("common.passwordInput")
    const [shown, setShown] = React.useState(false)
    const Icon = shown ? EyeOff : Eye
    return (
      <Input
        ref={ref}
        label={label}
        spellCheck={false}
        {...props}
        type={shown ? "text" : "password"}
        suffix={
          <button
            type="button"
            onClick={() => setShown((value) => !value)}
            aria-label={t(shown ? "hide" : "show", { label })}
            className="-m-1 flex rounded p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
          >
            <Icon className="h-4 w-4" aria-hidden />
          </button>
        }
      />
    )
  }
)
