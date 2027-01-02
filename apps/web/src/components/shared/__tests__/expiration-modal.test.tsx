import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { renderWithIntl } from "@/test/render-with-intl"

import { ExpirationModal } from "../expiration-modal"

it("stays open and says so when the date could not be saved", async () => {
  const onClose = jest.fn()
  const onSave = jest.fn().mockRejectedValueOnce(new Error("404")).mockResolvedValueOnce(undefined)
  renderWithIntl(<ExpirationModal secretKey="API_KEY" hasExpiration={false} onClose={onClose} onSave={onSave} onDelete={jest.fn()} />)
  const save = screen.getByRole("button", { name: "Salvar" })

  await userEvent.click(save)
  expect(await screen.findByRole("alert")).toHaveTextContent("Confira se o segredo existe neste ambiente")
  expect(onClose).not.toHaveBeenCalled()

  await userEvent.click(save)
  expect(onClose).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})
