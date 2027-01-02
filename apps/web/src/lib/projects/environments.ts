type Named = { name: string; is_default?: boolean }

const PRODUCTION = /^(prod|production|producao|produccion|live)$/

/** The live environment itself: a child (`production/wt-x`) only stores its own overrides. */
export function isProductionEnvironment(environment: Named | null | undefined): boolean {
  return PRODUCTION.test(environment?.name ?? "")
}

/**
 * The environment a screen starts on: the project's default unless that is production (every project is
 * created with production as its default), then development, then anything else that is not production.
 */
export function initialEnvironment<T extends Named>(environments: T[]): T | null {
  const safe = environments.filter((environment) => !isProductionEnvironment(environment))
  return (
    safe.find((environment) => environment.is_default) ??
    safe.find((environment) => environment.name === "development") ??
    safe[0] ??
    environments[0] ??
    null
  )
}

/** Link to a secret in an environment that has it: the page's own starting one may not. */
export function secretHref(projectId: string, key: string, holders: (Named & { id: string })[]): string {
  const environment = initialEnvironment(holders)
  return `/projects/${projectId}/secrets?key=${encodeURIComponent(key)}${environment ? `&env=${environment.id}` : ""}`
}
