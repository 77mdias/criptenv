import { useAuthStore } from "../auth"
import { useCryptoStore } from "../crypto"

it("signing out drops the vault key from memory", () => {
  useCryptoStore.getState().unlockProject("p1", {} as CryptoKey, "proof")
  useAuthStore.getState().clearAuth()

  expect(useCryptoStore.getState()).toMatchObject({ isUnlocked: false, keyMaterial: null, vaultProof: null, projectId: null })
})
