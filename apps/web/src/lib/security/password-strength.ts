export type StrengthLevel = "weak" | "fair" | "good" | "strong"

const COMMON_WORDS =
  /password|senha|contrasena|clave|qwerty|asdf|admin|welcome|letmein|iloveyou|dragon|monkey|master|segredo|secret|vault|cofre|boveda|criptenv|teste?|brasil|abc/g
const LEET: Record<string, string> = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", $: "s" }

/**
 * Rough strength for the meter, in bits: alphabet size times useful length. Common words, repeats and
 * sequences (aaa, 1234) count as one character.
 * shortcut: a guide with a short word list, never a gate; use zxcvbn if it ever has to refuse a password.
 */
export function passwordStrength(password: string): StrengthLevel {
  const plain = password.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  // Same length as `plain`, so a word found with its disguise (p4ssw0rd) is cut from the right place.
  const unmasked = plain.replace(/[013457@$]/g, (char) => LEET[char])
  const cuts = new Set<number>()
  for (const match of unmasked.matchAll(COMMON_WORDS)) {
    for (let i = 1; i < match[0].length; i++) cuts.add(match.index + i)
  }

  let useful = 0
  for (let i = 0; i < plain.length; i++) {
    const step = plain.charCodeAt(i) - plain.charCodeAt(i - 1)
    if (!cuts.has(i) && !(i > 0 && Math.abs(step) <= 1)) useful++
  }

  const alphabet =
    (/[a-z]/.test(password) ? 26 : 0) +
    (/[A-Z]/.test(password) ? 26 : 0) +
    (/[0-9]/.test(password) ? 10 : 0) +
    (/[^A-Za-z0-9]/.test(password) ? 33 : 0)
  const bits = useful * Math.log2(alphabet || 1)
  return bits < 40 ? "weak" : bits < 60 ? "fair" : bits < 80 ? "good" : "strong"
}
