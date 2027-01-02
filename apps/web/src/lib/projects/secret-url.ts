import { useSyncExternalStore } from "react"

const PARAM = "key"

const hashFor = (key: string) => `#${PARAM}=${encodeURIComponent(key)}`

/**
 * Link to a secret's details. Its name goes after the #, which the browser does not send with the page. (It
 * still shows in the browser's own history, and the calls to the API about that secret carry it.)
 */
export function secretUrl(projectId: string, key: string, environmentId?: string): string {
  return `/projects/${projectId}/secrets${environmentId ? `?env=${environmentId}` : ""}${hashFor(key)}`
}

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange)
  window.addEventListener("popstate", onChange)
  return () => {
    window.removeEventListener("hashchange", onChange)
    window.removeEventListener("popstate", onChange)
  }
}

/** The secret named in the address, or null. */
export function useSecretInUrl(): string | null {
  return useSyncExternalStore(
    subscribe,
    () => new URLSearchParams(window.location.hash.slice(1)).get(PARAM) || null,
    () => null
  )
}

/** Names (or drops) the secret in the address without a new history entry. */
export function setSecretInUrl(key: string | null): void {
  const { pathname, search } = window.location
  // Keeps the router's own state: an entry without it breaks the back button.
  window.history.replaceState(window.history.state, "", `${pathname}${search}${key ? hashFor(key) : ""}`)
  window.dispatchEvent(new Event("hashchange"))
}
