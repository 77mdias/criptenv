import COMMON_WORDS from "./common-words.json"

export type StrengthLevel = "weak" | "fair" | "good" | "strong"

const COMMON = new RegExp(COMMON_WORDS.join("|"), "g")
const YEAR = /(?:19|20)\d\d/g
const LEET: Record<string, string> = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", $: "s" }

/**
 * Strength in bits: alphabet size times useful length. Common words, years, repeats and sequences
 * (aaa, 1234) count as one character.
 * The CLI refuses the same passwords (apps/cli/src/criptenv/crypto/password_policy.py): change both, the
 * shared vectors in __tests__/password-vectors.json fail otherwise.
 */
export function passwordStrength(password: string): StrengthLevel {
  const plain = password.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  // Same length as `plain`, so a word found with its disguise (p4ssw0rd) is cut from the right place.
  const unmasked = plain.replace(/[013457@$]/g, (char) => LEET[char])
  const cuts = new Set<number>()
  for (const match of [...unmasked.matchAll(COMMON), ...plain.matchAll(YEAR)]) {
    for (let i = 1; i < match[0].length; i++) cuts.add(match.index + i)
  }

  // By whole characters, like the CLI: an emoji is two units here, and twelve equal ones would look varied.
  let useful = 0
  let index = 0
  let previous = NaN
  for (const char of plain) {
    const code = char.codePointAt(0)!
    if (!cuts.has(index) && !(Math.abs(code - previous) <= 1)) useful++
    previous = code
    index += char.length
  }

  const alphabet =
    (/[a-z]/.test(password) ? 26 : 0) +
    (/[A-Z]/.test(password) ? 26 : 0) +
    (/[0-9]/.test(password) ? 10 : 0) +
    (/[^A-Za-z0-9]/.test(password) ? 33 : 0)
  const bits = useful * Math.log2(alphabet || 1)
  return bits < 40 ? "weak" : bits < 60 ? "fair" : bits < 80 ? "good" : "strong"
}

export const MIN_VAULT_PASSWORD_LENGTH = 12

/**
 * Why a new vault password is refused, or null. Only for a new project or a password change: an existing
 * vault opens with whatever password it has. The server never sees the password, so the rule lives in the
 * clients.
 */
export function vaultPasswordProblem(password: string): "short" | "common" | null {
  if (Array.from(password).length < MIN_VAULT_PASSWORD_LENGTH) return "short"
  return passwordStrength(password) === "weak" ? "common" : null
}
