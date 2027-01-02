import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { authApi } from "@/lib/api"
import { ApiError } from "@/lib/api/client"
import { useAuthStore } from "@/stores/auth"
import { renderWithIntl } from "@/test/render-with-intl"

import AccountPage from "../../page"

jest.mock("@/lib/api", () => ({
  peekCached: () => null,
  authApi: { session: jest.fn(), getSessions: jest.fn(), listOAuthAccounts: jest.fn(), updateProfile: jest.fn() },
}))
jest.mock("../plan-card", () => ({ PlanCard: () => null }))
jest.mock("@/components/shared/security-issues-card", () => ({ SecurityIssuesCard: () => null }))

const USER = { id: "u1", email: "ana@example.com", name: "Ana", kdf_salt: "s", avatar_url: null, email_verified: true, two_factor_enabled: true }
const update = () => jest.mocked(authApi.updateProfile)
const code = () => screen.queryByLabelText("Código de verificação")

beforeEach(async () => {
  useAuthStore.setState({ user: USER as never })
  jest.mocked(authApi.session).mockResolvedValue(USER as never)
  jest.mocked(authApi.getSessions).mockResolvedValue([])
  jest.mocked(authApi.listOAuthAccounts).mockResolvedValue([])
  update().mockReset()
  renderWithIntl(<AccountPage />)
  await userEvent.click(await screen.findByRole("button", { name: /Editar/ }))
})

it("asks for the 2FA code only when the e-mail changes", async () => {
  update().mockResolvedValue({ ...USER, name: "Ana Maria" } as never)
  await userEvent.type(screen.getByDisplayValue("Ana"), " Maria")
  expect(code()).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole("button", { name: /Salvar/ }))
  await waitFor(() => expect(update()).toHaveBeenCalledWith({ name: "Ana Maria", email: "ana@example.com" }, undefined))
})

it("sends the code with the new e-mail, and keeps the form open when it is wrong", async () => {
  await userEvent.type(screen.getByDisplayValue("ana@example.com"), ".br")
  const save = screen.getByRole("button", { name: /Salvar/ })
  expect(save).toBeDisabled()

  update().mockRejectedValueOnce(new ApiError("no", 403, { detail: { code: "TWO_FACTOR_INVALID" } }))
  await userEvent.type(code()!, "111111{Enter}")
  expect(await screen.findByText(/Código inválido/)).toBeInTheDocument()

  update().mockResolvedValueOnce({ ...USER, email: "ana@example.com.br" } as never)
  await userEvent.type(code()!, "123456")
  await userEvent.click(save)
  await waitFor(() => expect(code()).not.toBeInTheDocument())
  expect(update()).toHaveBeenLastCalledWith({ name: "Ana", email: "ana@example.com.br" }, "123456")
})
