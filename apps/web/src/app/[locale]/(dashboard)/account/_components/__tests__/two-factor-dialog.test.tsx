import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { authApi } from "@/lib/api"
import { ApiError, type User } from "@/lib/api/client"
import { useAuthStore } from "@/stores/auth"
import { renderWithIntl } from "@/test/render-with-intl"
import { TwoFactorDialog } from "../two-factor-dialog"

jest.mock("@/lib/api", () => ({ authApi: { disable2FA: jest.fn(), setup2FA: jest.fn() } }))

const disable2FA = jest.mocked(authApi.disable2FA)
const button = () => screen.getByRole("button", { name: "Desativar" })

function open(hasPassword: boolean) {
  useAuthStore.setState({ user: { id: "u1", two_factor_enabled: true } as User })
  const onDisabled = jest.fn()
  renderWithIntl(<TwoFactorDialog turnOn={false} hasPassword={hasPassword} onClose={jest.fn()} onStarted={jest.fn()} onDisabled={onDisabled} />)
  return onDisabled
}

describe("TwoFactorDialog", () => {
  beforeEach(() => disable2FA.mockReset())
  afterEach(() => useAuthStore.setState({ user: null }))

  it("asks for the password and the code", async () => {
    disable2FA.mockResolvedValue({ message: "ok" })
    const onDisabled = open(true)
    await userEvent.type(screen.getByLabelText("Código de verificação"), "123456")
    expect(button()).toBeDisabled()
    await userEvent.type(screen.getByLabelText("Sua senha"), "minha-senha")
    await userEvent.click(button())
    expect(disable2FA).toHaveBeenCalledWith({ password: "minha-senha" }, "123456")
    expect(onDisabled).toHaveBeenCalledTimes(1)
  })

  it("asks only for the code when the account has no password", async () => {
    disable2FA.mockResolvedValue({ message: "ok" })
    const onDisabled = open(false)
    expect(screen.queryByLabelText("Sua senha")).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText("Código de verificação"), "123456")
    await userEvent.click(button())
    expect(disable2FA).toHaveBeenCalledWith({}, "123456")
    expect(onDisabled).toHaveBeenCalledTimes(1)
  })

  it("says which one was refused, and stays open", async () => {
    const onDisabled = open(true)
    await userEvent.type(screen.getByLabelText("Sua senha"), "errada")
    await userEvent.type(screen.getByLabelText("Código de verificação"), "123456")
    disable2FA.mockRejectedValueOnce(new ApiError("x", 403, { detail: { code: "PASSWORD_INCORRECT" } }))
    await userEvent.click(button())
    expect(await screen.findByRole("alert")).toHaveTextContent("Senha incorreta")

    disable2FA.mockRejectedValueOnce(new ApiError("Invalid", 403, { detail: { code: "TWO_FACTOR_INVALID" } }))
    await userEvent.click(button())
    expect(await screen.findByText("Código inválido. Confira e tente de novo.")).toBeInTheDocument()
    expect(onDisabled).not.toHaveBeenCalled()
  })

  it("asks for the password to turn it on, and hands over what to set up", async () => {
    const setup = { secret_uri: "otpauth://x", backup_codes: ["A"] }
    jest.mocked(authApi.setup2FA).mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(setup)
    const onStarted = jest.fn()
    renderWithIntl(<TwoFactorDialog turnOn hasPassword onClose={jest.fn()} onStarted={onStarted} onDisabled={jest.fn()} />)
    expect(screen.queryByLabelText("Código de verificação")).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText("Sua senha"), "minha-senha")
    await userEvent.click(screen.getByRole("button", { name: "Ativar" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Erro ao configurar 2FA")
    await userEvent.click(screen.getByRole("button", { name: "Ativar" }))
    expect(authApi.setup2FA).toHaveBeenLastCalledWith({ password: "minha-senha" }, undefined)
    expect(onStarted).toHaveBeenCalledWith(setup)
  })
})
