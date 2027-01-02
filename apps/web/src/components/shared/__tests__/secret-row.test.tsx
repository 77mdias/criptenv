import { act, fireEvent, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { SecretRow, type DecryptedSecret } from "../secret-row"

import { renderWithIntl } from "@/test/render-with-intl"
import secretsPtBR from "../../../../messages/pt-BR/secrets.json"

const render = (ui: React.ReactElement) =>
  renderWithIntl(ui, { messages: { secrets: secretsPtBR } })

const secret: DecryptedSecret = {
  key: "DATABASE_URL",
  value: "postgres://localhost",
  daysUntilExpiration: 3,
  expiresAt: "2026-06-01",
}

describe("SecretRow", () => {
  it("reveals and hides secret values", async () => {
    render(
      <SecretRow secret={secret} environmentName="Production" onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()} onEdit={jest.fn()} onDelete={jest.fn()} />
    )

    expect(screen.queryByText(secret.value)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Revelar secret" }))
    expect(screen.getByText(secret.value)).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Ocultar secret" }))
    expect(screen.queryByText(secret.value)).not.toBeInTheDocument()
  })

  it("keeps the value hidden when the access could not be recorded", async () => {
    const onReveal = jest.fn().mockResolvedValue(false)
    render(
      <SecretRow secret={secret} environmentName="Production" onReveal={onReveal} onCopy={jest.fn()} onEdit={jest.fn()} onDelete={jest.fn()} />
    )
    await userEvent.click(screen.getByRole("button", { name: "Revelar secret" }))

    expect(onReveal).toHaveBeenCalledWith(secret)
    expect(screen.queryByText(secret.value)).not.toBeInTheDocument()
  })

  it("hides a revealed value by itself after 30 seconds", async () => {
    jest.useFakeTimers()
    try {
      render(
        <SecretRow secret={secret} environmentName="Production" onReveal={async () => true} onCopy={jest.fn()} onEdit={jest.fn()} onDelete={jest.fn()} />
      )
      await act(async () => fireEvent.click(screen.getByRole("button", { name: "Revelar secret" })))
      act(() => void jest.advanceTimersByTime(29_000))
      expect(screen.getByText(secret.value)).toBeInTheDocument()
      act(() => void jest.advanceTimersByTime(1_000))
      expect(screen.queryByText(secret.value)).not.toBeInTheDocument()
    } finally {
      jest.useRealTimers()
    }
  })

  it("labels the variable with its kind and still reveals a Secret", async () => {
    render(
      <SecretRow
        secret={{ ...secret, kind: "secret" }}
        environmentName="Production"
        onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()}
        onEdit={jest.fn()}
        onDelete={jest.fn()}
      />
    )

    expect(screen.getByText("Secret")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Revelar secret" }))
    expect(screen.getByText(secret.value)).toBeInTheDocument()
  })

  it("labels a variable without kind as Config", () => {
    render(
      <SecretRow secret={secret} environmentName="Production" onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()} onEdit={jest.fn()} onDelete={jest.fn()} />
    )

    expect(screen.getByText("Config")).toBeInTheDocument()
  })

  it("fires copy, edit, and delete callbacks", async () => {
    const onCopy = jest.fn()
    const onEdit = jest.fn()
    const onDelete = jest.fn()

    render(
      <SecretRow secret={secret} environmentName="Production" onReveal={jest.fn().mockResolvedValue(true)} onCopy={onCopy} onEdit={onEdit} onDelete={onDelete} />
    )

    expect(screen.getByText("3 dias")).toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: "Copiar valor" }))
    await userEvent.click(screen.getByRole("button", { name: "Editar secret" }))
    await userEvent.click(screen.getByRole("button", { name: "Remover secret" }))

    expect(onCopy).toHaveBeenCalledWith(secret)
    expect(onEdit).toHaveBeenCalledWith(secret)
    expect(onDelete).toHaveBeenCalledWith(secret)
  })

  it("hides admin-only actions for non-admin project roles", () => {
    render(
      <SecretRow
        secret={secret}
        environmentName="Production"
        canManageSecrets={false}
        onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()}
        onEdit={jest.fn()}
        onDelete={jest.fn()}
        onRotate={jest.fn()}
        onSetExpiration={jest.fn()}
      />
    )

    expect(screen.getByRole("button", { name: "Copiar valor" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Editar secret" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Rotacionar secret" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Configurar expiração" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Remover secret" })).not.toBeInTheDocument()
  })
  it("renders selectable checkbox for admin bulk actions", async () => {
    const onSelectChange = jest.fn()

    render(
      <SecretRow
        secret={secret}
        environmentName="Production"
        canManageSecrets
        selectable
        selected={false}
        onSelectChange={onSelectChange}
        onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()}
        onEdit={jest.fn()}
        onDelete={jest.fn()}
      />
    )

    await userEvent.click(screen.getByRole("checkbox", { name: "Selecionar secret DATABASE_URL" }))

    expect(onSelectChange).toHaveBeenCalledWith(secret, true)
  })

  it("does not render selectable checkbox for non-admin roles", () => {
    render(
      <SecretRow
        secret={secret}
        environmentName="Production"
        canManageSecrets={false}
        selectable
        selected
        onSelectChange={jest.fn()}
        onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()}
        onEdit={jest.fn()}
        onDelete={jest.fn()}
      />
    )

    expect(screen.queryByRole("checkbox", { name: "Selecionar secret DATABASE_URL" })).not.toBeInTheDocument()
  })

  it("shows an inherited value with its origin and only override and unset as changes", async () => {
    const onEdit = jest.fn()
    const onDelete = jest.fn()
    const inherited: DecryptedSecret = { key: "DATABASE_URL", value: "postgres://dev", inheritedFrom: "dev" }
    render(
      <SecretRow
        secret={inherited}
        environmentName="dev/wt-x"
        selectable
        onSelectChange={jest.fn()}
        onReveal={jest.fn().mockResolvedValue(true)} onCopy={jest.fn()}
        onEdit={onEdit}
        onDelete={onDelete}
        onRotate={jest.fn()}
        onSetExpiration={jest.fn()}
      />
    )

    expect(screen.getByText("herdada de dev")).toBeInTheDocument()
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Rotacionar secret" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Configurar expiração" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Remover secret" })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: "Sobrescrever neste ambiente" }))
    await userEvent.click(screen.getByRole("button", { name: "Remover herança" }))
    expect(onEdit).toHaveBeenCalledWith(inherited)
    expect(onDelete).toHaveBeenCalledWith(inherited)
  })
})
