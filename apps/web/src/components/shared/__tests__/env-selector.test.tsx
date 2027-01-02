import { screen } from "@testing-library/react"

import type { Environment } from "@/lib/api"
import { renderWithIntl } from "@/test/render-with-intl"

import { EnvSelector } from "../env-selector"

function env(name: string, restricted: boolean): Environment {
  return { id: name, project_id: "p", name, display_name: null, restricted, created_at: "", updated_at: "" }
}

describe("EnvSelector", () => {
  it("marks a restricted environment with a lock and leaves the others plain", () => {
    renderWithIntl(
      <EnvSelector
        environments={[env("production", false), env("db-admin", true)]}
        activeEnvironmentId="production"
        onSelect={() => {}}
      />,
    )

    expect(screen.getAllByLabelText("Restrito a administradores")).toHaveLength(1)
    expect(screen.getByRole("tab", { name: /db-admin/ })).toContainElement(
      screen.getByLabelText("Restrito a administradores"),
    )
  })

  it("marks production, and only production, as the live environment", () => {
    renderWithIntl(
      <EnvSelector
        environments={[env("production", false), env("development", false)]}
        activeEnvironmentId="development"
        onSelect={() => {}}
      />,
    )

    expect(screen.getByRole("tab", { name: /Produção/ })).toContainElement(screen.getByLabelText("ambiente no ar"))
    expect(screen.getAllByLabelText("ambiente no ar")).toHaveLength(1)
  })

  it("translates the seeded names and keeps a name someone typed", () => {
    renderWithIntl(
      <EnvSelector
        environments={[
          { ...env("development", false), display_name: "Development" },
          { ...env("staging", false), display_name: "Testes da equipe" },
          env("qa", false),
        ]}
        activeEnvironmentId="development"
        onSelect={() => {}}
      />,
    )

    expect(screen.getAllByRole("tab").map((tab) => tab.firstChild?.textContent)).toEqual([
      "Desenvolvimento", "Testes da equipe", "qa",
    ])
  })
})
