import { act, renderHook, waitFor } from "@testing-library/react"
import { NextIntlClientProvider } from "next-intl"
import type { ReactNode } from "react"

import { environmentsApi, integrationsApi, projectsApi, rotationApi, vaultApi } from "@/lib/api"
import { ApiError } from "@/lib/api/client"
import secretsPtBR from "../../../../../../../../messages/pt-BR/secrets.json"

import { useProjectSecrets } from "../use-project-secrets"

jest.mock("@/lib/api", () => ({
  environmentsApi: { list: jest.fn() },
  integrationsApi: { list: jest.fn(), sync: jest.fn() },
  projectsApi: { get: jest.fn() },
  rotationApi: { listExpiring: jest.fn(), rotateSecret: jest.fn() },
  vaultApi: { pull: jest.fn(), push: jest.fn(), getVersion: jest.fn(), recordAccess: jest.fn() },
  peekCached: () => null,
}))
// Stand-ins for Web Crypto, absent in jsdom: "encryption" prefixes the value.
jest.mock("@/lib/crypto", () => ({
  deriveProjectEnvironmentKey: jest.fn().mockResolvedValue({}),
  encrypt: jest.fn(async (value: string) => ({ ciphertext: `enc:${value}`, iv: "iv", authTag: "tag" })),
  decrypt: jest.fn(async (ciphertext: string) => ciphertext.replace("enc:", "")),
}))

const blob = (ciphertext: string, version: number) => ({ key_id: "API_KEY", ciphertext, iv: "iv", auth_tag: "tag", version, kind: "secret" })

it("rotating shows the new value, sends it to hosting and does not push the vault again", async () => {
  jest.mocked(environmentsApi.list).mockResolvedValue({ environments: [{ id: "e-dev", name: "development" }] } as never)
  jest.mocked(projectsApi.get).mockResolvedValue({ id: "p1" } as never)
  jest.mocked(rotationApi.listExpiring).mockResolvedValue({ items: [] } as never)
  jest.mocked(vaultApi.getVersion).mockResolvedValue({ blob_count: 1, version: 2 })
  jest.mocked(vaultApi.recordAccess).mockResolvedValue(undefined)
  jest.mocked(vaultApi.push).mockRejectedValue(new ApiError("Version conflict detected", 409, {}))
  jest.mocked(integrationsApi.list).mockResolvedValue({
    integrations: [{ id: "i1", auto_sync_targets: { "e-dev": "preview" } }], features: ["auto_sync"],
  } as never)
  jest.mocked(integrationsApi.sync).mockResolvedValue({ success: true } as never)
  // The server holds whatever the last rotation stored.
  let stored = blob("enc:old-fake", 2)
  jest.mocked(vaultApi.pull).mockImplementation(async () => ({ blobs: [stored], version: stored.version }) as never)
  jest.mocked(rotationApi.rotateSecret).mockImplementation(async (_project, _env, _key, body) => {
    stored = blob(body.new_value, 3)
    return {} as never
  })
  Object.defineProperty(globalThis.crypto, "randomUUID", { value: () => "new-fake", configurable: true })

  const { result } = renderHook(() => useProjectSecrets("p1"), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <NextIntlClientProvider locale="pt-BR" messages={{ secrets: secretsPtBR }}>{children}</NextIntlClientProvider>
    ),
  })
  await waitFor(() => expect(result.current.state.activeEnv?.id).toBe("e-dev"))
  act(() => result.current.actions.unlockVault({ keyMaterial: {} as CryptoKey, vaultProof: "proof" }))
  await waitFor(() => expect(result.current.state.secrets[0]?.value).toBe("old-fake"))

  await act(() => result.current.actions.rotateSecret(result.current.state.secrets[0]))

  expect(result.current.state.error).toBeNull()
  expect(result.current.state.secrets[0].value).toBe("newfake")
  expect(result.current.state.vaultVersion).toBe(3)
  expect(vaultApi.push).not.toHaveBeenCalled()
  expect(rotationApi.rotateSecret).toHaveBeenCalledWith("p1", "e-dev", "API_KEY", expect.objectContaining({ expected_version: 2 }))
  await waitFor(() =>
    expect(integrationsApi.sync).toHaveBeenCalledWith("p1", "i1", expect.objectContaining({
      secrets: [expect.objectContaining({ key: "API_KEY", value: "newfake" })],
    }))
  )
})
