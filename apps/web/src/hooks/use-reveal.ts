import { useEffect, useState } from "react"

/** How long a revealed value stays on screen. */
export const REVEAL_MS = 30_000

/**
 * Show/hide for a stored value. `authorize` runs before every reveal (it records the access) and the value
 * stays hidden unless it resolves true; once shown, it hides by itself. Without `authorize` (a value the
 * person is typing) it is a plain toggle.
 */
export function useReveal(authorize?: () => Promise<boolean>) {
  const [revealed, setRevealed] = useState(false)
  const [pending, setPending] = useState(false)
  const expires = Boolean(authorize)

  useEffect(() => {
    if (!revealed || !expires) return
    const timer = window.setTimeout(() => setRevealed(false), REVEAL_MS)
    return () => window.clearTimeout(timer)
  }, [revealed, expires])

  const toggle = async () => {
    if (revealed || !authorize) {
      setRevealed(!revealed)
      return
    }
    setPending(true)
    try {
      if (await authorize()) setRevealed(true)
    } finally {
      setPending(false)
    }
  }

  return { revealed, pending, toggle }
}
