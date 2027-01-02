import { passwordStrength, vaultPasswordProblem } from "../password-strength"
import vectors from "./password-vectors.json"

// The CLI runs the same file (apps/cli/tests/test_password_policy.py).
it.each(vectors)("%p is %s", (password, level) => {
  expect(passwordStrength(password)).toBe(level)
})

describe("vaultPasswordProblem", () => {
  it("asks for 12 characters, whatever they are", () => {
    expect(vaultPasswordProblem("tR7#kQ9zLw2")).toBe("short")
    expect(vaultPasswordProblem("tR7#kQ9zLw2&")).toBeNull()
  })

  it("refuses long passwords made of common words, years and sequences", () => {
    for (const password of ["VaultPassw0rd!", "iloveyou2026", "aaaaaaaaaaaa", "123456789012", "Cofre-Projeto-2027"]) {
      expect(vaultPasswordProblem(password)).toBe("common")
    }
  })

  it("accepts a phrase without symbols or numbers", () => {
    expect(vaultPasswordProblem("girafa azul come pastel")).toBeNull()
  })
})
