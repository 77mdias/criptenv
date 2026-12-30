/**
 * CriptEnv Crypto Module — Zero-Knowledge Encryption
 *
 * All encryption happens client-side. The server stores only ciphertext;
 * provider sync is the exception: it relays plaintext values through the API, never stored.
 * Uses AES-GCM 256-bit with PBKDF2 key derivation.
 */

const PBKDF2_ITERATIONS = 100_000
const SALT_LENGTH = 32
const IV_LENGTH = 12
const KEY_LENGTH = 256
const VAULT_VERIFIER_TEXT = "criptenv-vault-verifier-v1"
const VAULT_HKDF_INFO = "criptenv-vault-v1"

export interface ProjectVaultConfig {
  version: number
  kdf: "PBKDF2-SHA256" | string
  iterations: number
  salt: string
  proof_salt: string
  verifier_iv: string
  verifier_ciphertext: string
  verifier_auth_tag: string
}

export interface ProjectVaultMaterial {
  keyMaterial: CryptoKey
  vaultProof: string
}

export class CryptoError extends Error {
  constructor(message: string, public code: string) {
    super(message)
    this.name = "CryptoError"
  }
}

/**
 * Generate a random salt for PBKDF2 key derivation
 */
export function generateSalt(): Uint8Array {
  return crypto.getRandomValues(new Uint8Array(SALT_LENGTH))
}

/**
 * Derive a session key from a master password using PBKDF2
 */
export async function deriveSessionKey(
  password: string,
  salt: Uint8Array
): Promise<CryptoKey> {
  const encoder = new TextEncoder()
  const keyMaterial = await crypto.subtle.importKey(
    "raw",
    encoder.encode(password),
    "PBKDF2",
    false,
    ["deriveBits", "deriveKey"]
  )

  return crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: salt.buffer as ArrayBuffer,
      iterations: PBKDF2_ITERATIONS,
      hash: "SHA-256",
    },
    keyMaterial,
    { name: "AES-GCM", length: KEY_LENGTH },
    false,
    ["encrypt", "decrypt"]
  )
}

async function derivePbkdf2Bits(
  password: string,
  salt: Uint8Array,
  iterations: number
): Promise<Uint8Array> {
  const encoder = new TextEncoder()
  const keyMaterial = await crypto.subtle.importKey(
    "raw",
    encoder.encode(password),
    "PBKDF2",
    false,
    ["deriveBits"]
  )

  const bits = await crypto.subtle.deriveBits(
    {
      name: "PBKDF2",
      salt: salt.buffer as ArrayBuffer,
      iterations,
      hash: "SHA-256",
    },
    keyMaterial,
    KEY_LENGTH
  )

  return new Uint8Array(bits)
}

async function importAesKey(rawKey: Uint8Array): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", rawKey, { name: "AES-GCM" }, false, ["encrypt", "decrypt"])
}

export async function importHkdfKey(rawKey: Uint8Array): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", rawKey, "HKDF", false, ["deriveKey"])
}

export async function deriveSessionKeyFromBase64Salt(
  password: string,
  saltBase64: string
): Promise<CryptoKey> {
  return deriveSessionKey(password, base64ToBuffer(saltBase64))
}

export async function deriveVaultProof(
  password: string,
  proofSaltBase64: string,
  iterations = PBKDF2_ITERATIONS
): Promise<string> {
  const proof = await derivePbkdf2Bits(password, base64ToBuffer(proofSaltBase64), iterations)
  return bufferToBase64(proof)
}

export async function buildProjectVaultConfig(
  password: string
): Promise<{ vaultConfig: ProjectVaultConfig; vaultProof: string }> {
  const salt = generateSalt()
  const proofSalt = generateSalt()
  const masterBits = await derivePbkdf2Bits(password, salt, PBKDF2_ITERATIONS)
  const masterAesKey = await importAesKey(masterBits)
  const verifier = await encrypt(VAULT_VERIFIER_TEXT, masterAesKey)

  const vaultConfig: ProjectVaultConfig = {
    version: 1,
    kdf: "PBKDF2-SHA256",
    iterations: PBKDF2_ITERATIONS,
    salt: bufferToBase64(salt),
    proof_salt: bufferToBase64(proofSalt),
    verifier_iv: verifier.iv,
    verifier_ciphertext: verifier.ciphertext,
    verifier_auth_tag: verifier.authTag,
  }

  return {
    vaultConfig,
    vaultProof: await deriveVaultProof(password, vaultConfig.proof_salt, vaultConfig.iterations),
  }
}

export async function unlockProjectVault(
  password: string,
  vaultConfig: ProjectVaultConfig
): Promise<ProjectVaultMaterial> {
  const iterations = vaultConfig.iterations || PBKDF2_ITERATIONS
  const masterBits = await derivePbkdf2Bits(password, base64ToBuffer(vaultConfig.salt), iterations)
  const masterAesKey = await importAesKey(masterBits)
  const verifier = await decrypt(
    vaultConfig.verifier_ciphertext,
    masterAesKey,
    vaultConfig.verifier_iv,
    vaultConfig.verifier_auth_tag
  )

  if (verifier !== VAULT_VERIFIER_TEXT) {
    throw new CryptoError("Invalid vault password", "INVALID_VAULT_PASSWORD")
  }

  return {
    keyMaterial: await importHkdfKey(masterBits),
    vaultProof: await deriveVaultProof(password, vaultConfig.proof_salt, iterations),
  }
}

export async function deriveProjectEnvironmentKey(
  keyMaterial: CryptoKey,
  environmentId: string
): Promise<CryptoKey> {
  return crypto.subtle.deriveKey(
    {
      name: "HKDF",
      hash: "SHA-256",
      salt: new TextEncoder().encode(environmentId),
      info: new TextEncoder().encode(VAULT_HKDF_INFO),
    },
    keyMaterial,
    { name: "AES-GCM", length: KEY_LENGTH },
    false,
    ["encrypt", "decrypt"]
  )
}

/**
 * Encrypt plaintext using AES-GCM 256-bit
 */
export async function encrypt(
  plaintext: string,
  key: CryptoKey,
  aad?: string
): Promise<{ iv: string; ciphertext: string; authTag: string }> {
  const encoder = new TextEncoder()
  const iv = crypto.getRandomValues(new Uint8Array(IV_LENGTH))

  try {
    const encrypted = await crypto.subtle.encrypt(
      { name: "AES-GCM", iv, ...additionalData(aad) },
      key,
      encoder.encode(plaintext)
    )

    const encryptedArray = new Uint8Array(encrypted)
    const ciphertext = encryptedArray.slice(0, -16)
    const authTag = encryptedArray.slice(-16)

    return {
      iv: bufferToBase64(iv),
      ciphertext: bufferToBase64(ciphertext),
      authTag: bufferToBase64(authTag),
    }
  } catch {
    throw new CryptoError("Encryption failed", "ENCRYPTION_FAILED")
  }
}

export async function checksum(value: string): Promise<string> {
  const bytes = new TextEncoder().encode(value)
  const digest = await crypto.subtle.digest("SHA-256", bytes)
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("")
}

/**
 * Decrypt ciphertext using AES-GCM 256-bit
 */
export async function decrypt(
  ciphertext: string,
  key: CryptoKey,
  iv: string,
  authTag: string,
  aad?: string
): Promise<string> {
  const ctBuffer = base64ToBuffer(ciphertext)
  const ivBuffer = base64ToBuffer(iv)
  const authTagBuffer = base64ToBuffer(authTag)

  const encryptedData = new Uint8Array(ctBuffer.length + authTagBuffer.length)
  encryptedData.set(ctBuffer)
  encryptedData.set(authTagBuffer, ctBuffer.length)

  try {
    const decrypted = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: ivBuffer.buffer as ArrayBuffer, ...additionalData(aad) },
      key,
      encryptedData
    )

    return new TextDecoder().decode(decrypted)
  } catch {
    throw new CryptoError("Decryption failed", "DECRYPTION_FAILED")
  }
}

// --- Helpers ---

/** Optional AES-GCM associated data: binds a ciphertext to its context without encrypting it. */
function additionalData(aad?: string): { additionalData?: Uint8Array } {
  return aad === undefined ? {} : { additionalData: new TextEncoder().encode(aad) }
}

export function bufferToBase64(buffer: Uint8Array): string {
  let binary = ""
  for (let i = 0; i < buffer.length; i++) {
    binary += String.fromCharCode(buffer[i])
  }
  return btoa(binary)
}

export function base64ToBuffer(base64: string): Uint8Array {
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes
}
