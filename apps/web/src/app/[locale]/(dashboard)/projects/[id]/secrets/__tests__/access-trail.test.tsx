import { act, renderHook, waitFor } from "@testing-library/react"
import { NextIntlClientProvider } from "next-intl"
import type { ReactNode } from "react"

import { environmentsApi, projectsApi, rotationApi, vaultApi } from "@/lib/api"
import { useToastStore } from "@/stores/toast"
import secretsPtBR from "../../../../../../../../messages/pt-BR/secrets.json"

import { useProjectSecrets } from "../use-project-secrets"

jest.mock("@/lib/api", () => ({
  environmentsApi: { list: jest.fn() },
  projectsApi: { get: jest.fn() },
  rotationApi: { listExpiring: jest.fn(), readVersion: jest.fn() },
  vaultApi: { pull: jest.fn(), getVersion: jest.fn(), recordAccess: jest.fn() },
  peekCached: () => null,
}))
// Web Crypto is not in jsdom: these stand-ins leave the text as it is.
jest.mock("@/lib/crypto", () => ({
  deriveProjectEnvironmentKey: jest.fn().mockResolvedValue({}),
  encrypt: jest.fn(),
  decrypt: jest.fn(async (ciphertext: string) => ciphertext),
}))

const env = (id: string, name: string, is_default = false) => ({ id, name, is_default, project_id: "p1", display_name: null })
const secret = { key: "API_KEY", value: "plaintext-canary" }
const recordAccess = jest.mocked(vaultApi.recordAccess)
const writeText = jest.fn()

const renderProject = () =>
  renderHook(() => useProjectSecrets("p1"), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <NextIntlClientProvider locale="pt-BR" messages={{ secrets: secretsPtBR }}>
        {children}
      </NextIntlClientProvider>
    ),
  })

async function openProject() {
  const view = renderProject()
  await waitFor(() => {
    expect(view.result.current.state.activeEnv).not.toBeNull()
    expect(view.result.current.state.vaultLoading).toBe(false)
  })
  return view.result
}

describe("access trail of the secrets page", () => {
  beforeEach(() => {
    jest.mocked(environmentsApi.list).mockResolvedValue({
      environments: [env("e-prod", "production", true), env("e-dev", "development")],
    } as never)
    jest.mocked(projectsApi.get).mockResolvedValue({ id: "p1" } as never)
    jest.mocked(rotationApi.listExpiring).mockResolvedValue({ items: [] } as never)
    jest.mocked(vaultApi.pull).mockResolvedValue({ blobs: [], version: 1 })
    jest.mocked(vaultApi.getVersion).mockResolvedValue({ blob_count: 0, version: 1 })
    recordAccess.mockReset().mockResolvedValue(undefined)
    writeText.mockReset().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true })
  })

  it("starts in development and records copy, unlock, lock and wrong password without any value", async () => {
    const result = await openProject()
    expect(result.current.state.activeEnv?.id).toBe("e-dev")

    await act(() => result.current.actions.copySecret(secret))
    act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof-canary" }))
    act(() => result.current.actions.lockVault())
    act(() => result.current.actions.reportUnlockFailure())

    expect(writeText).toHaveBeenCalledWith("plaintext-canary")
    expect(recordAccess.mock.calls).toEqual([
      ["p1", "e-dev", "secret.copied", "API_KEY"],
      ["p1", "e-dev", "vault.unlocked", undefined],
      ["p1", "e-dev", "vault.locked", undefined],
      ["p1", "e-dev", "vault.unlock_failed", undefined],
    ])
    expect(JSON.stringify(recordAccess.mock.calls)).not.toContain("canary")
  })

  it("copies nothing and refuses the reveal when the access cannot be recorded", async () => {
    const result = await openProject()
    recordAccess.mockRejectedValue(new Error("offline"))

    await act(() => result.current.actions.copySecret(secret))
    expect(writeText).not.toHaveBeenCalled()
    expect(useToastStore.getState().message).toMatch(/não pôde ser registrado na auditoria/)
    await expect(act(() => result.current.actions.authorizeAccess("secret.revealed", "API_KEY"))).resolves.toBe(false)
  })

  it("copies nothing when the vault is locked while the access is being recorded", async () => {
    const result = await openProject()
    act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof" }))
    let finish = () => {}
    recordAccess.mockReturnValueOnce(new Promise((resolve) => (finish = () => resolve(undefined))))

    const copying = result.current.actions.copySecret(secret)
    act(() => result.current.actions.lockVault())
    await act(async () => {
      finish()
      await copying
    })
    expect(writeText).not.toHaveBeenCalled()
  })

  it("records and copies nothing when the password asked for a production value is wrong", async () => {
    const result = await openProject()
    useToastStore.getState().dismiss()

    await act(() => result.current.actions.copySecret(secret, Promise.reject(new Error("wrong password"))))
    expect(recordAccess).not.toHaveBeenCalled()
    expect(writeText).not.toHaveBeenCalled()
    expect(useToastStore.getState().message).toBeNull()
  })

  it("decrypts a previous version, and gives nothing back when the server refuses it", async () => {
    const result = await openProject()
    act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof" }))
    await waitFor(() => expect(result.current.state.vaultLoading).toBe(false))

    jest.mocked(rotationApi.readVersion).mockResolvedValueOnce({ ciphertext: "old-canary", iv: "", auth_tag: "" } as never)
    await act(async () => expect(await result.current.actions.readVersion("API_KEY", "v1")).toBe("old-canary"))
    expect(rotationApi.readVersion).toHaveBeenCalledWith("p1", "e-dev", "API_KEY", "v1")

    jest.mocked(rotationApi.readVersion).mockRejectedValueOnce(new Error("offline"))
    await act(async () => expect(await result.current.actions.readVersion("API_KEY", "v1")).toBeNull())
    expect(useToastStore.getState().message).toMatch(/Não foi possível abrir esta versão/)
  })

  it("drops the values of the environment it leaves, even while the next one has not loaded", async () => {
    const blob = { key_id: "API_KEY", ciphertext: "live-canary", iv: "", auth_tag: "", version: 1, kind: null }
    jest.mocked(vaultApi.pull).mockImplementation(async (_project, environmentId) =>
      environmentId === "e-prod" ? ({ blobs: [blob], version: 1 } as never) : new Promise(() => {}),
    )
    const { result } = renderProject()
    act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof" }))
    await waitFor(() => expect(result.current.state.activeEnv).not.toBeNull())
    act(() => result.current.actions.setActiveEnv(env("e-prod", "production") as never))
    await waitFor(() => expect(result.current.state.visibleSecrets).toHaveLength(1))

    act(() => result.current.actions.setActiveEnv(env("e-dev", "development") as never))
    expect(result.current.state.activeEnv?.id).toBe("e-dev")
    expect(result.current.state.visibleSecrets).toEqual([])
  })
})
