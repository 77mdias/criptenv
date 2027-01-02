import { initialEnvironment, isProductionEnvironment, secretHref } from "../environments"

const env = (name: string, is_default = false) => ({ name, is_default })

describe("initialEnvironment", () => {
  it("opens a new project in development, not in its default production", () => {
    const seeded = [env("production", true), env("development"), env("staging")]
    expect(initialEnvironment(seeded)?.name).toBe("development")
  })

  it("respects a default someone set to another environment", () => {
    expect(initialEnvironment([env("qa", true), env("development"), env("production")])?.name).toBe("qa")
  })

  it("avoids production without a development, and uses it only when nothing else exists", () => {
    expect(initialEnvironment([env("production", true), env("staging")])?.name).toBe("staging")
    expect(initialEnvironment([env("production", true)])?.name).toBe("production")
    expect(initialEnvironment([])).toBeNull()
  })
})

it("tells production from its children and lookalikes", () => {
  expect(["production", "prod", "producao"].every((name) => isProductionEnvironment({ name }))).toBe(true)
  expect(["production/wt-x", "pre-production", "development"].some((name) => isProductionEnvironment({ name }))).toBe(false)
  expect(isProductionEnvironment(null)).toBe(false)
})

it("links to an environment that holds the key, production only when it is the only one", () => {
  const prod = { id: "e-prod", name: "production", is_default: true }
  const staging = { id: "e-stg", name: "staging" }
  expect(secretHref("p1", "A/B", [prod, staging])).toBe("/projects/p1/secrets?key=A%2FB&env=e-stg")
  expect(secretHref("p1", "KEY", [prod])).toBe("/projects/p1/secrets?key=KEY&env=e-prod")
  expect(secretHref("p1", "KEY", [])).toBe("/projects/p1/secrets?key=KEY")
})
