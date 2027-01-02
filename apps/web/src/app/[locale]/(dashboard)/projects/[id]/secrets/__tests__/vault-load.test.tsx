import { act, renderHook, waitFor } from "@testing-library/react"
import { NextIntlClientProvider } from "next-intl"
import type { ReactNode } from "react"

import { environmentsApi, projectsApi, rotationApi, vaultApi } from "@/lib/api"
import { useCryptoStore } from "@/stores/crypto"
import secretsPtBR from "../../../../../../../../messages/pt-BR/secrets.json"

import { useProjectSecrets } from "../use-project-secrets"

jest.mock("@/lib/api", () => ({
  environmentsApi: { list: jest.fn() },
  integrationsApi: { list: jest.fn().mockResolvedValue({ integrations: [], features: [] }) },
  projectsApi: { get: jest.fn() },
  rotationApi: { listExpiring: jest.fn() },
  vaultApi: { pull: jest.fn(), push: jest.fn(), getVersion: jest.fn(), recordAccess: jest.fn() },
  peekCached: () => null,
}))
// Stand-ins for Web Crypto, absent in jsdom: "encryption" prefixes the value.
jest.mock("@/lib/crypto", () => ({
  checksum: jest.fn().mockResolvedValue("sum"),
  deriveProjectEnvironmentKey: jest.fn().mockResolvedValue({}),
  encrypt: jest.fn(async (value: string) => ({ ciphertext: `enc:${value}`, iv: "iv", authTag: "tag" })),
  decrypt: jest.fn(async (ciphertext: string) => ciphertext.replace("enc:", "")),
}))

const A = { id: "e-a", name: "development" }
const B = { id: "e-b", name: "staging" }
// Same version on both: the server could not tell a save based on the wrong environment.
const vaultOf = (id: string) => ({
  version: 2,
  blobs: [{ key_id: `ONLY_${id === "e-a" ? "A" : "B"}`, ciphertext: `enc:${id}`, iv: "iv", auth_tag: "tag", checksum: "sum", version: 2 }],
})

async function openVault() {
  const { result } = renderHook(() => useProjectSecrets("p1"), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <NextIntlClientProvider locale="pt-BR" messages={{ secrets: secretsPtBR }}>{children}</NextIntlClientProvider>
    ),
  })
  await waitFor(() => expect(result.current.state.activeEnv?.id).toBe("e-a"))
  act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof" }))
  return result
}
const keys = (result: Awaited<ReturnType<typeof openVault>>) => result.current.state.secrets.map((secret) => secret.key)

beforeEach(() => {
  jest.clearAllMocks()
  act(() => useCryptoStore.getState().clearSession())
  jest.mocked(environmentsApi.list).mockResolvedValue({ environments: [A, B] } as never)
  jest.mocked(projectsApi.get).mockResolvedValue({ id: "p1" } as never)
  jest.mocked(rotationApi.listExpiring).mockResolvedValue({ items: [] } as never)
  jest.mocked(vaultApi.getVersion).mockResolvedValue({ blob_count: 1, version: 2 })
  jest.mocked(vaultApi.recordAccess).mockResolvedValue(undefined)
  jest.mocked(vaultApi.pull).mockImplementation(async (_project, id) => vaultOf(id) as never)
})

it("an answer that arrives after leaving the environment does not land on the next one", async () => {
  const result = await openVault()
  await waitFor(() => expect(keys(result)).toEqual(["ONLY_A"]))

  let answerLate = () => {}
  jest.mocked(vaultApi.pull).mockImplementationOnce(
    () => new Promise((resolve) => (answerLate = () => resolve(vaultOf("e-a") as never)))
  )
  act(() => result.current.actions.refreshVault())
  act(() => result.current.actions.setActiveEnv(B as never))
  await waitFor(() => expect(keys(result)).toEqual(["ONLY_B"]))

  await act(async () => answerLate())
  expect(keys(result)).toEqual(["ONLY_B"])
  expect(result.current.state.vaultLoading).toBe(false)
})

it("does not save an environment whose secrets did not load: the others would be deleted", async () => {
  const result = await openVault()
  await waitFor(() => expect(keys(result)).toEqual(["ONLY_A"]))

  jest.mocked(vaultApi.pull).mockRejectedValue(new Error("offline"))
  act(() => result.current.actions.refreshVault())
  await waitFor(() => expect(result.current.state.error).not.toBeNull())
  await act(() => result.current.actions.saveSecret({ key: "NEW", value: "fake", kind: "secret" } as never))

  expect(vaultApi.push).not.toHaveBeenCalled()
  expect(result.current.state.error).not.toBeNull()
})
