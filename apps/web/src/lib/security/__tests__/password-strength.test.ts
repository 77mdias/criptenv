import { passwordStrength } from "../password-strength"

describe("passwordStrength", () => {
  it.each([
    ["", "weak"],
    ["abcdefgh", "weak"],
    ["12345678", "weak"],
    ["aaaaaaaaaaaaaaaa", "weak"],
    ["Password123!", "weak"],
    ["p4ssw0rd2026", "weak"],
    ["Senha@2026", "weak"],
    ["tR7#kQ9z", "fair"],
    ["tR7#kQ9zLw2", "good"],
    ["girafa azul come pastel", "strong"],
    ["tR7#kQ9zLw2&mXp5", "strong"],
  ])("%p is %s", (password, level) => {
    expect(passwordStrength(password)).toBe(level)
  })
})
