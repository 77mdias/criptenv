import { useState } from "react"
import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { renderWithIntl } from "@/test/render-with-intl"

import { ImportModal } from "../import-modal"

function ToggledImport(props: Omit<React.ComponentProps<typeof ImportModal>, "open">) {
  const [open, setOpen] = useState(true)
  return (
    <>
      <button onClick={() => setOpen(true)}>reopen</button>
      <ImportModal {...props} open={open} onOpenChange={setOpen} />
    </>
  )
}

describe("ImportModal", () => {
  it("only imports into production after the confirmation", async () => {
    const onImport = jest.fn().mockResolvedValue(true)
    renderWithIntl(<ImportModal open productionName="Production" onOpenChange={jest.fn()} onImport={onImport} />)
    await userEvent.type(screen.getByPlaceholderText(/API_KEY/), "API_KEY=fake")

    const submit = screen.getByRole("button", { name: "Importar" })
    expect(submit).toBeDisabled()
    await userEvent.click(screen.getByRole("checkbox", { name: /gravar em Production/ }))
    await userEvent.click(submit)

    await waitFor(() => expect(onImport).toHaveBeenCalledWith([{ key: "API_KEY", value: "fake" }]))
  })

  it("forgets the text and the confirmation of a cancelled import", async () => {
    const props = { productionName: "Production", onOpenChange: jest.fn(), onImport: jest.fn() }
    const { unmount } = renderWithIntl(<ToggledImport {...props} />)
    await userEvent.type(screen.getByPlaceholderText(/API_KEY/), "API_KEY=fake")
    await userEvent.click(screen.getByRole("checkbox", { name: /gravar em Production/ }))
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }))
    await userEvent.click(screen.getByRole("button", { name: "reopen" }))

    expect(screen.getByPlaceholderText(/API_KEY/)).toHaveValue("")
    expect(screen.getByRole("checkbox", { name: /gravar em Production/ })).not.toBeChecked()
    unmount()
  })
})
