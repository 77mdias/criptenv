import { screen } from "@testing-library/react"
import { renderWithIntl } from "@/test/render-with-intl"
import { ProblemToVaultSection } from "../problem-to-vault-section"

jest.mock("gsap", () => ({
  __esModule: true,
  default: {
    registerPlugin: jest.fn(),
    context: jest.fn((fn: () => void) => {
      fn()
      return { revert: jest.fn() }
    }),
    from: jest.fn(),
    fromTo: jest.fn(),
    set: jest.fn(),
    utils: {
      toArray: jest.fn(() => []),
    },
  },
}))

jest.mock("gsap/ScrollTrigger", () => ({
  ScrollTrigger: {
    create: jest.fn(),
  },
}))

describe("ProblemToVaultSection", () => {
  it("renders the vault ceremony copy and technical proof points", () => {
    renderWithIntl(<ProblemToVaultSection />)

    expect(
      screen.getByRole("heading", {
        name: /Do \.env solto ao vault selado/i,
      }),
    ).toBeInTheDocument()

    expect(screen.getByText("plain env")).toBeInTheDocument()
    expect(screen.getByText("AES-GCM local seal")).toBeInTheDocument()
    expect(screen.getByText("encrypted vault")).toBeInTheDocument()
    expect(screen.getByText("server stores: ciphertext")).toBeInTheDocument()
    expect(screen.getByText("vault password: never sent")).toBeInTheDocument()
    expect(screen.getByText("audit log: per project")).toBeInTheDocument()
  })
})
