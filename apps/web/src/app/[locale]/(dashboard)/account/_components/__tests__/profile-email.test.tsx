import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { authApi } from "@/lib/api"
import { ApiError } from "@/lib/api/client"
import { useAuthStore } from "@/stores/auth"
import { renderWithIntl } from "@/test/render-with-intl"

import AccountPage from "../../page"

jest.mock("@/lib/api", () => ({
  peekCached: () => null,
  authApi: { session: jest.fn(), getSessions: jest.fn(), listOAuthAccounts: jest.fn(), updateProfile: jest.fn(), forgotPassword: jest.fn() },
}))
jest.mock("../plan-card", () => ({ PlanCard: () => null }))
jest.mock("@/components/shared/security-issues-card", () => ({ SecurityIssuesCard: () => null }))

const USER = { id: "u1", email: "ana@example.com", name: "Ana", kdf_salt: "s", avatar_url: null, email_verified: true, two_factor_enabled: true, has_password: true }
const update = () => jest.mocked(authApi.updateProfile)
const code = () => screen.queryByLabelText("Código de verificação")
const password = () => screen.queryByLabelText("Senha atual")

async function edit(user = USER) {
  useAuthStore.setState({ user: user as never })
  jest.mocked(authApi.session).mockResolvedValue(user as never)
  jest.mocked(authApi.getSessions).mockResolvedValue([])
  jest.mocked(authApi.listOAuthAccounts).mockResolvedValue([])
  update().mockReset()
  renderWithIntl(<AccountPage />)
  await userEvent.click(await screen.findByRole("button", { name: /Editar/ }))
}

it("asks for the password and the 2FA code only when the e-mail changes", async () => {
  await edit()
  update().mockResolvedValue({ ...USER, name: "Ana Maria" } as never)
  await userEvent.type(screen.getByDisplayValue("Ana"), " Maria")
  expect(code()).not.toBeInTheDocument()
  expect(password()).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: /Salvar/ }))
  await waitFor(() => expect(update()).toHaveBeenCalledWith({ name: "Ana Maria", email: "ana@example.com" }, undefined))
})

it("sends the password and the code with the new e-mail, and keeps the form open when one is wrong", async () => {
  await edit()
  await userEvent.type(screen.getByDisplayValue("ana@example.com"), ".br")
  const save = screen.getByRole("button", { name: /Salvar/ })
  await userEvent.type(code()!, "123456")
  expect(save).toBeDisabled()

  update().mockRejectedValueOnce(new ApiError("no", 403, { detail: { code: "PASSWORD_INCORRECT" } }))
  await userEvent.type(password()!, "errada{Enter}")
  expect(await screen.findByText(/Senha incorreta/)).toBeInTheDocument()

  update().mockRejectedValueOnce(new ApiError("no", 403, { detail: { code: "TWO_FACTOR_INVALID" } }))
  await userEvent.clear(password()!)
  await userEvent.type(password()!, "minha-senha{Enter}")
  expect(await screen.findByText(/Código inválido/)).toBeInTheDocument()

  update().mockResolvedValueOnce({ ...USER, email: "ana@example.com.br" } as never)
  await userEvent.type(code()!, "123456")
  await userEvent.click(save)
  await waitFor(() => expect(code()).not.toBeInTheDocument())
  expect(update()).toHaveBeenLastCalledWith({ name: "Ana", email: "ana@example.com.br", password: "minha-senha" }, "123456")
})

it("offers the link to create a password to an account that has none", async () => {
  jest.mocked(authApi.forgotPassword).mockResolvedValue({ message: "ok" })
  await edit({ ...USER, has_password: false })
  await userEvent.type(screen.getByDisplayValue("ana@example.com"), ".br")
  expect(password()).not.toBeInTheDocument()
  expect(code()).not.toBeInTheDocument()
  expect(screen.getByRole("button", { name: /Salvar/ })).toBeDisabled()

  await userEvent.click(screen.getByRole("button", { name: "Enviar link para criar a senha" }))
  // To the address on file, not to the one being typed.
  expect(authApi.forgotPassword).toHaveBeenCalledWith({ email: "ana@example.com" })
  expect(await screen.findByText("Enviamos o link para o seu e-mail atual.")).toBeInTheDocument()
  expect(update()).not.toHaveBeenCalled()
})
