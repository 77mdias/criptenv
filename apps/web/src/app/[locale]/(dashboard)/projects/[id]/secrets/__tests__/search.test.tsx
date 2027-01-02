import { screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { renderWithIntl } from "@/test/render-with-intl"

import { SecretsClient } from "../secrets-client"
import { useProjectSecrets } from "../use-project-secrets"

jest.mock("../use-project-secrets", () => ({ useProjectSecrets: jest.fn() }))
jest.mock("next/navigation", () => ({
  ...jest.requireActual("next/navigation"),
  useSearchParams: () => new URLSearchParams(),
}))
jest.mock("@/i18n/navigation", () => ({
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
  usePathname: () => "/projects/p1/secrets",
  useRouter: () => ({ replace: jest.fn() }),
}))

const development = { id: "e-dev", name: "development" }
const secrets = ["API_KEY", "API_URL", "DATABASE_URL"].map((key) => ({ key, value: `fake-${key}` }))
const deleteSecrets = jest.fn().mockResolvedValue(undefined)

beforeEach(() => {
  deleteSecrets.mockClear()
  jest.mocked(useProjectSecrets).mockReturnValue({
    state: {
      project: { id: "p1", current_user_role: "owner" }, environments: [development], activeEnv: development,
      activeEnvName: "Desenvolvimento", secrets, visibleSecrets: secrets, secretsWithExpiration: secrets, unsetKeys: [],
      expirations: [], secretCounts: {}, activeSecretCount: 3, vaultVersion: 1, isProjectUnlocked: true,
    },
    actions: { deleteSecrets, authorizeAccess: jest.fn().mockResolvedValue(true), setFormOpen: jest.fn() },
  } as never)
})

const rows = () => screen.queryAllByRole("button", { name: /^Ver detalhes de/ }).map((row) => row.textContent)
const search = () => screen.getByRole("searchbox", { name: "Buscar chave neste ambiente" })

describe("search in the secrets list", () => {
  it("filters by key name, ignoring case, and says when nothing matches", async () => {
    renderWithIntl(<SecretsClient projectId="p1" />)
    expect(rows()).toHaveLength(3)

    await userEvent.type(search(), "api")
    expect(rows()).toEqual(["API_KEY", "API_URL"])

    // A value is never searched: the query would say whether a secret contains a text.
    await userEvent.clear(search())
    await userEvent.type(search(), "fake")
    expect(rows()).toEqual([])
    expect(screen.getByRole("status")).toHaveTextContent("Nenhuma chave com “fake” neste ambiente.")
  })

  it("selects and deletes only what the search shows", async () => {
    renderWithIntl(<SecretsClient projectId="p1" />)
    await userEvent.type(search(), "api")
    await userEvent.click(screen.getByRole("checkbox", { name: "Selecionar todas as secrets deste ambiente" }))
    await userEvent.click(screen.getByRole("button", { name: "Excluir selecionadas" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Excluir 2 secrets" }))

    await waitFor(() => expect(deleteSecrets).toHaveBeenCalledWith(["API_KEY", "API_URL"], undefined))
  })
})
