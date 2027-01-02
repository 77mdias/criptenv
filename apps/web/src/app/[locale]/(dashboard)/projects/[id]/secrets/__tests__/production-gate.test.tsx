import { act, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { unlockProjectVault } from "@/lib/crypto"
import { useCryptoStore } from "@/stores/crypto"
import { renderWithIntl } from "@/test/render-with-intl"

import { PASSWORD_GRACE_MS } from "../production-gate"
import { SecretsClient } from "../secrets-client"
import { useProjectSecrets } from "../use-project-secrets"

jest.mock("../use-project-secrets", () => ({ useProjectSecrets: jest.fn() }))
jest.mock("@/lib/crypto", () => ({ unlockProjectVault: jest.fn() }))
jest.mock("@/components/shared/secret-detail-sheet", () => ({
  SecretDetailSheet: ({ onRevealVersion }: { onRevealVersion: (id: string) => Promise<string | null> }) => (
    <button onClick={() => void onRevealVersion("v1")}>open version</button>
  ),
}))
jest.mock("next/navigation", () => ({
  ...jest.requireActual("next/navigation"),
  useSearchParams: () => new URLSearchParams(),
}))
jest.mock("@/i18n/navigation", () => ({
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
  usePathname: () => "/projects/p1/secrets",
  useRouter: () => ({ replace: jest.fn() }),
}))

const PROD = { id: "e-prod", name: "production" }
const CHILD = { id: "e-wt", name: "development/wt-x", parent_id: "e-dev" }
const authorizeAccess = jest.fn()
const copySecret = jest.fn()
const openEditForm = jest.fn()
const readVersion = jest.fn()
const reportUnlockFailure = jest.fn()

function open(environment: object, secret: object = { key: "API_KEY", value: "fake-live-value" }, state: object = {}) {
  jest.mocked(useProjectSecrets).mockReturnValue({
    state: {
      project: { id: "p1", current_user_role: "owner", vault_config: {} }, environments: [environment], activeEnv: environment,
      activeEnvName: "Ambiente", secrets: [secret], visibleSecrets: [secret], secretsWithExpiration: [secret], unsetKeys: [],
      expirations: [], secretCounts: {}, activeSecretCount: 1, vaultVersion: 1, isProjectUnlocked: true, exportOpen: false, ...state,
    },
    actions: { authorizeAccess, copySecret, openEditForm, readVersion, reportUnlockFailure, setFormOpen: jest.fn(), setExportOpen: jest.fn() },
  } as never)
  renderWithIntl(<SecretsClient projectId="p1" />)
}
const typedAgo = (ms: number) => act(() => useCryptoStore.setState({ passwordAt: Date.now() - ms }))
const reveal = () => userEvent.click(screen.getByRole("button", { name: "Revelar secret" }))
const gate = () => screen.queryByRole("dialog", { name: "Confirme a senha do cofre" })
async function type(password: string) {
  await userEvent.type(screen.getByLabelText("Senha do cofre"), password)
  await userEvent.click(screen.getByRole("button", { name: "Confirmar" }))
}

describe("production gate", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    authorizeAccess.mockResolvedValue(true)
    jest.mocked(unlockProjectVault).mockImplementation(async (password) => {
      if (password !== "girafa azul") throw new Error("wrong")
      return {} as never
    })
  })

  it("asks for the password again after 5 minutes, and releases nothing for a wrong one", async () => {
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await reveal()
    expect(gate()).toBeInTheDocument()

    await type("errada")
    expect(await screen.findByText("Senha incorreta. Nada foi liberado.")).toBeInTheDocument()
    expect(reportUnlockFailure).toHaveBeenCalledWith()
    expect(authorizeAccess).not.toHaveBeenCalled()

    await userEvent.clear(screen.getByLabelText("Senha do cofre"))
    await type("girafa azul")
    expect(await screen.findByText("fake-live-value")).toBeInTheDocument()
    expect(gate()).not.toBeInTheDocument()
    expect(authorizeAccess).toHaveBeenCalledTimes(1)
    expect(authorizeAccess).toHaveBeenCalledWith("secret.revealed", "API_KEY")
  })

  it("does not ask within 5 minutes of the password, counted from the unlock too", async () => {
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS - 5000)
    await reveal()
    expect(await screen.findByText("fake-live-value")).toBeInTheDocument()
    expect(gate()).not.toBeInTheDocument()
  })

  it("keeps the value hidden when it is cancelled, and can be asked again", async () => {
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await reveal()
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }))

    expect(authorizeAccess).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByRole("button", { name: "Revelar secret" })).toBeEnabled())
    await reveal()
    expect(gate()).toBeInTheDocument()
  })

  it("releases nothing when cancelled while the right password is still being checked", async () => {
    let finish = () => {}
    jest.mocked(unlockProjectVault).mockReturnValue(new Promise((resolve) => (finish = () => resolve({} as never))))
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    const copyButton = screen.getByRole("button", { name: "Copiar valor" })
    await userEvent.click(copyButton)
    await type("girafa azul")
    const [, confirmed] = copySecret.mock.calls[0]
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }))

    act(() => finish())
    await expect(confirmed).rejects.toThrow()
    // Not a wrong password, and not good for the next 5 minutes either.
    expect(reportUnlockFailure).not.toHaveBeenCalled()
    expect(Date.now() - useCryptoStore.getState().passwordAt!).toBeGreaterThan(PASSWORD_GRACE_MS)
    await waitFor(() => expect(copyButton).toHaveFocus())
  })

  it("covers exporting: nothing is recorded, so nothing is downloaded, before the password", async () => {
    open(PROD, undefined, { exportOpen: true })
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    authorizeAccess.mockResolvedValue(false)
    await userEvent.click(screen.getByRole("button", { name: "Baixar .env" }))
    expect(gate()).toBeInTheDocument()
    expect(authorizeAccess).not.toHaveBeenCalled()

    await type("girafa azul")
    await waitFor(() => expect(authorizeAccess).toHaveBeenCalledWith("vault.exported"))
  })

  it("covers copying, handing over the check that is still running", async () => {
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await userEvent.click(screen.getByRole("button", { name: "Copiar valor" }))
    expect(copySecret).not.toHaveBeenCalled()

    await type("errada")
    const [, confirmed] = copySecret.mock.calls[0]
    await expect(confirmed).rejects.toThrow()
  })

  it("covers a previous value", async () => {
    window.history.replaceState(null, "", "/projects/p1/secrets#key=API_KEY")
    open(PROD)
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await userEvent.click(screen.getByText("open version"))
    expect(gate()).toBeInTheDocument()
    expect(readVersion).not.toHaveBeenCalled()

    await type("girafa azul")
    await waitFor(() => expect(readVersion).toHaveBeenCalledWith("API_KEY", "v1"))
  })

  it("covers a production value inherited by another environment, and only that", async () => {
    open(CHILD, { key: "API_KEY", value: "fake-live-value", inheritedFrom: "production" })
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await reveal()
    expect(gate()).toBeInTheDocument()
  })

  it("covers overriding an inherited production value, which would become the child's own", async () => {
    open(CHILD, { key: "API_KEY", value: "fake-live-value", inheritedFrom: "production" })
    await typedAgo(PASSWORD_GRACE_MS + 1000)
    await userEvent.click(screen.getByRole("button", { name: "Sobrescrever neste ambiente" }))
    expect(gate()).toBeInTheDocument()
    expect(openEditForm).not.toHaveBeenCalled()

    await type("girafa azul")
    await waitFor(() => expect(openEditForm).toHaveBeenCalledTimes(1))
  })

  it("never asks outside production", async () => {
    open(CHILD, { key: "API_KEY", value: "fake-dev-value", inheritedFrom: "development" })
    await typedAgo(PASSWORD_GRACE_MS * 10)
    await reveal()
    expect(await screen.findByText("fake-dev-value")).toBeInTheDocument()
  })
})
