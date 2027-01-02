import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { authApi } from "@/lib/api"
import { ApiError } from "@/lib/api/client"
import { renderWithIntl } from "@/test/render-with-intl"

import { DeleteAccountCard } from "../delete-account-card"

jest.mock("@/lib/api", () => ({ authApi: { deleteAccount: jest.fn() } }))
jest.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}))

const deleteAccount = jest.mocked(authApi.deleteAccount)

async function confirm(word = "DELETAR") {
  const handlers = { onDeleted: jest.fn(), onError: jest.fn() }
  renderWithIntl(<DeleteAccountCard {...handlers} />)
  await userEvent.click(screen.getByRole("button", { name: "Excluir conta" }))
  await userEvent.type(screen.getByRole("textbox"), word)
  await userEvent.click(screen.getByRole("button", { name: "Deletar permanentemente" }))
  return handlers
}

describe("DeleteAccountCard", () => {
  beforeEach(() => deleteAccount.mockReset())

  it("names the projects with other members, linked to where they are solved, and deletes nothing", async () => {
    deleteAccount.mockRejectedValue(new ApiError("You own projects", 409, {
      detail: { code: "ACCOUNT_OWNS_SHARED_PROJECTS", projects: [{ id: "p1", name: "loja" }] },
    }))
    const { onDeleted, onError } = await confirm()

    expect(await screen.findByRole("alert")).toHaveTextContent("Nada foi apagado")
    expect(screen.getByRole("link", { name: "loja" })).toHaveAttribute("href", "/projects/p1/members")
    expect(onDeleted).not.toHaveBeenCalled()
    expect(onError).not.toHaveBeenCalled()
  })

  it("asks for the word first", async () => {
    const { onError } = await confirm("deletar")
    expect(deleteAccount).not.toHaveBeenCalled()
    expect(onError).toHaveBeenCalledTimes(1)
  })

  it("reports any other failure", async () => {
    deleteAccount.mockRejectedValue(new ApiError("The payment provider is unavailable.", 502, { detail: "x" }))
    const { onDeleted, onError } = await confirm()
    expect(onError).toHaveBeenCalledWith("The payment provider is unavailable.")
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(onDeleted).not.toHaveBeenCalled()
  })

  it("does not offer to cancel what is already being deleted", async () => {
    deleteAccount.mockReturnValue(new Promise(() => {}))
    await confirm()
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeDisabled()
  })

  it("signs out once the account is gone", async () => {
    deleteAccount.mockResolvedValue({ message: "ok" })
    const { onDeleted } = await confirm()
    expect(onDeleted).toHaveBeenCalledTimes(1)
  })
})
