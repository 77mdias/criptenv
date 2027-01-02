import { create } from "zustand"

/**
 * Crypto store — holds encryption keys in memory ONLY.
 * NEVER persisted to localStorage/sessionStorage.
 * Keys are lost on page refresh (user must re-enter password).
 */
interface CryptoState {
  projectId: string | null
  keyMaterial: CryptoKey | null
  vaultProof: string | null
  isUnlocked: boolean
  /** When the vault password was last typed (ms): production asks for it again after a while. */
  passwordAt: number | null
  unlockProject: (projectId: string, keyMaterial: CryptoKey, vaultProof: string) => void
  /** The password was typed again and checked, with the vault already open. */
  confirmPassword: () => void
  clearSession: () => void
}

export const useCryptoStore = create<CryptoState>((set) => ({
  projectId: null,
  keyMaterial: null,
  vaultProof: null,
  isUnlocked: false,
  passwordAt: null,
  unlockProject: (projectId, keyMaterial, vaultProof) =>
    set({
      projectId,
      keyMaterial,
      vaultProof,
      isUnlocked: true,
      passwordAt: Date.now(),
    }),
  confirmPassword: () => set({ passwordAt: Date.now() }),
  clearSession: () =>
    set({
      projectId: null,
      keyMaterial: null,
      vaultProof: null,
      isUnlocked: false,
      passwordAt: null,
    }),
}))
