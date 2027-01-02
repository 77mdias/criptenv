import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { renderWithIntl } from "@/test/render-with-intl"

import { ExpirationModal } from "../expiration-modal"

it("stays open and says so when the date could not be saved", async () => {
  const onClose = jest.fn()
  const onSave = jest.fn().mockRejectedValueOnce(new Error("404")).mockResolvedValueOnce(undefined)
  renderWithIntl(<ExpirationModal secretKey="API_KEY" onClose={onClose} onSave={onSave} onDelete={jest.fn()} />)
  const save = screen.getByRole("button", { name: "Salvar" })

  await userEvent.click(save)
  expect(await screen.findByRole("alert")).toHaveTextContent("Confira se o segredo existe neste ambiente")
  expect(onClose).not.toHaveBeenCalled()

  await userEvent.click(save)
  expect(onClose).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole("alert")).not.toBeInTheDocument()
})

it("says what auto-rotation does, and opens with what was saved", async () => {
  const onSave = jest.fn().mockResolvedValue(undefined)
  renderWithIntl(
    <ExpirationModal
      secretKey="JWT_SECRET"
      expiration={{ rotation_policy: "auto", notify_days_before: 7, rotation_days: 90, expires_at: "2027-01-10T00:00:00Z" }}
      onClose={jest.fn()} onSave={onSave} onDelete={jest.fn()}
    />
  )
  const policy = screen.getByRole("combobox")
  expect(policy).toHaveValue("auto")
  expect(screen.getByRole("status")).toHaveTextContent("o valor é trocado por um aleatório")
  expect(screen.getByRole("link", { name: "Como agendar" })).toHaveAttribute("href", expect.stringContaining("/docs/guides/secret-rotation"))
  // The days before only apply to the policy that warns before.
  expect(screen.getAllByRole("spinbutton")).toHaveLength(1)

  await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
  expect(onSave).toHaveBeenCalledWith(90, "auto", 7)

  await userEvent.selectOptions(policy, "notify")
  expect(screen.queryByRole("status")).not.toBeInTheDocument()
  expect(screen.getAllByRole("spinbutton")).toHaveLength(2)
})

it.each([[83, "83"], [-3, "30"]])("opens with what is left of the deadline (%s days)", (left, shown) => {
  const expires_at = new Date(Date.now() + left * 24 * 60 * 60 * 1000).toISOString()
  renderWithIntl(
    <ExpirationModal
      secretKey="API_KEY"
      expiration={{ rotation_policy: "notify", notify_days_before: 14, rotation_days: null, expires_at }}
      onClose={jest.fn()} onSave={jest.fn()} onDelete={jest.fn()}
    />
  )
  expect(screen.getAllByRole("spinbutton").map((input) => (input as HTMLInputElement).value)).toEqual([shown, "14"])
})
