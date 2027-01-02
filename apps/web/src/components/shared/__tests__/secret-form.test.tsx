import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { SecretForm } from "../secret-form"

import { renderWithIntl } from "@/test/render-with-intl"
import secretsPtBR from "../../../../messages/pt-BR/secrets.json"

const render = (ui: React.ReactElement) =>
  renderWithIntl(ui, { messages: { secrets: secretsPtBR } })

describe("SecretForm", () => {
  it("renders nothing when closed", () => {
    const { container } = render(
      <SecretForm open={false} title="Novo Secret" onOpenChange={jest.fn()} onSubmit={jest.fn()} />
    )

    expect(container.firstChild).toBeNull()
  })

  it("uppercases the key and submits valid secrets", async () => {
    const onSubmit = jest.fn()

    render(
      <SecretForm open title="Novo Secret" onOpenChange={jest.fn()} onSubmit={onSubmit} />
    )

    await userEvent.type(screen.getByLabelText("Chave"), "database_url")
    await userEvent.type(screen.getByLabelText("Valor"), "postgres://localhost")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        key: "DATABASE_URL",
        value: "postgres://localhost",
        kind: "secret",
      })
    )
  })

  it("toggles the value between hidden and visible", async () => {
    render(
      <SecretForm open title="Novo Secret" onOpenChange={jest.fn()} onSubmit={jest.fn()} />
    )

    const valueInput = screen.getByLabelText("Valor")
    expect(valueInput).toHaveAttribute("type", "password")

    await userEvent.click(screen.getByRole("button", { name: "Mostrar valor" }))
    expect(valueInput).toHaveAttribute("type", "text")

    await userEvent.click(screen.getByRole("button", { name: "Ocultar valor" }))
    expect(valueInput).toHaveAttribute("type", "password")
  })

  it("starts a new variable as Secret and warns when Config is chosen", async () => {
    render(<SecretForm open title="Novo Secret" onOpenChange={jest.fn()} onSubmit={jest.fn()} />)

    expect(screen.getByRole("group", { name: "Tipo" })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: /Secret/ })).toBeChecked()
    expect(screen.getByRole("radio", { name: /Config/ })).not.toBeChecked()
    expect(screen.queryByText(/Config fica legível na hospedagem/)).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole("radio", { name: /Config/ }))
    expect(screen.getByText(/Config fica legível na hospedagem/)).toBeInTheDocument()
  })

  it("does not show an example key that could pass for a filled value", () => {
    render(<SecretForm open title="Novo Secret" onOpenChange={jest.fn()} onSubmit={jest.fn()} />)

    expect(screen.getByLabelText("Chave")).toHaveAttribute("placeholder", "Digite o nome da chave")
  })

  it("asks for a confirmation before saving to production", async () => {
    const onSubmit = jest.fn()
    render(
      <SecretForm open title="Novo Secret" productionName="Production" onOpenChange={jest.fn()} onSubmit={onSubmit} />
    )
    await userEvent.type(screen.getByLabelText("Chave"), "api_key")
    await userEvent.type(screen.getByLabelText("Valor"), "fake")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))

    expect(screen.getByText("Marque a confirmação para gravar neste ambiente.")).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole("checkbox", { name: "Confirmo que quero gravar em Production." }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ key: "API_KEY", value: "fake", kind: "secret" }))
  })

  it("submits the chosen kind", async () => {
    const onSubmit = jest.fn()
    render(<SecretForm open title="Novo Secret" onOpenChange={jest.fn()} onSubmit={onSubmit} />)

    await userEvent.type(screen.getByLabelText("Chave"), "database_url")
    await userEvent.type(screen.getByLabelText("Valor"), "postgres://localhost")
    await userEvent.click(screen.getByRole("radio", { name: /Config/ }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        key: "DATABASE_URL",
        value: "postgres://localhost",
        kind: "config",
      })
    )
  })

  it("starts from the kind of the variable being edited", () => {
    render(
      <SecretForm
        open
        title="Editar"
        initialValue={{ key: "A_KEY", value: "1", kind: "secret" }}
        onOpenChange={jest.fn()}
        onSubmit={jest.fn()}
      />
    )

    expect(screen.getByRole("radio", { name: /Secret/ })).toBeChecked()
  })

  it("editing a variable whose kind was never chosen keeps it unchosen unless the type is picked", async () => {
    const onSubmit = jest.fn()
    render(
      <SecretForm
        open
        title="Editar"
        initialValue={{ key: "OLD_KEY", value: "1" }}
        onOpenChange={jest.fn()}
        onSubmit={onSubmit}
      />
    )

    await userEvent.clear(screen.getByLabelText("Valor"))
    await userEvent.type(screen.getByLabelText("Valor"), "2")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ key: "OLD_KEY", value: "2" }))
  })

  it("shows validation errors and calls cancel handlers", async () => {
    const onOpenChange = jest.fn()
    const onSubmit = jest.fn()

    render(
      <SecretForm open title="Novo Secret" onOpenChange={onOpenChange} onSubmit={onSubmit} />
    )

    await userEvent.type(screen.getByLabelText("Chave"), "AB")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))

    expect(await screen.findByText("Chave deve ter 3-64 caracteres")).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })

  it("records the access before showing the value of an existing variable", async () => {
    const onReveal = jest.fn().mockResolvedValueOnce(false).mockResolvedValue(true)
    render(
      <SecretForm
        open
        title="Editar"
        initialValue={{ key: "A_KEY", value: "stored", kind: "secret" }}
        onReveal={onReveal}
        onOpenChange={jest.fn()}
        onSubmit={jest.fn()}
      />
    )
    await userEvent.click(screen.getByRole("button", { name: "Mostrar valor" }))
    expect(onReveal).toHaveBeenCalledWith("A_KEY")
    expect(screen.getByLabelText("Valor")).toHaveAttribute("type", "password")

    await userEvent.click(screen.getByRole("button", { name: "Mostrar valor" }))
    expect(screen.getByLabelText("Valor")).toHaveAttribute("type", "text")
  })
})
