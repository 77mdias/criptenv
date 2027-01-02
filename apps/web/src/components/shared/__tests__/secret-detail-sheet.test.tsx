import { useState } from "react"
import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { SecretDetailSheet } from "../secret-detail-sheet"
import { rotationApi } from "@/lib/api"
import { renderWithIntl } from "@/test/render-with-intl"

jest.mock("@/lib/api", () => ({
  rotationApi: { getRotationHistory: jest.fn(), listVersions: jest.fn() },
}))

const api = rotationApi as jest.Mocked<typeof rotationApi>

const environment = { id: "env-1", name: "production", display_name: "Production" } as never

const baseProps = {
  projectId: "project-1",
  environment,
  secretKey: "API_KEY",
  canManageSecrets: true,
  historyVersion: 1,
  onRevealVersion: jest.fn(),
  onCopy: jest.fn(),
  onRotate: jest.fn(),
  onSetExpiration: jest.fn(),
  onClose: jest.fn(),
}

describe("SecretDetailSheet", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    api.listVersions.mockResolvedValue({
      items: [{ id: "ver-2", version: 2, replaced_at: new Date().toISOString(), replaced_by_name: "Bia" }],
      keep: 10,
    })
    api.getRotationHistory.mockResolvedValue({
      items: [
        {
          id: "r1",
          secret_key: "API_KEY",
          previous_version: 2,
          new_version: 3,
          rotated_by: "user-1",
          rotated_by_name: "Ana",
          rotated_at: new Date().toISOString(),
          reason: "Manual rotation via web dashboard",
        },
      ],
      total: 1,
    })
  })

  it("shows the rotation history while the vault is locked, without value actions", async () => {
    renderWithIntl(<SecretDetailSheet {...baseProps} />)

    expect(screen.getByRole("dialog", { name: "API_KEY" })).toBeInTheDocument()
    expect(await screen.findByText("v2 → v3")).toBeInTheDocument()
    expect(screen.getByText("Rotação manual pelo dashboard")).toBeInTheDocument()
    expect(screen.getByText("por Ana")).toBeInTheDocument()
    expect(screen.getByText(/quando, por quem e por que o valor foi rotacionado/)).toBeInTheDocument()
    expect(api.getRotationHistory).toHaveBeenCalledWith("project-1", "env-1", "API_KEY")
    expect(screen.getByText(/Destrave o cofre/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Copiar valor" })).not.toBeInTheDocument()
  })

  it("copies and rotates through the page flows when the vault is unlocked", async () => {
    const secret = { key: "API_KEY", value: "s3cr3t" }
    renderWithIntl(<SecretDetailSheet {...baseProps} secret={secret} />)

    await userEvent.click(screen.getByRole("button", { name: "Copiar valor" }))
    expect(baseProps.onCopy).toHaveBeenCalledWith(secret)
    await userEvent.click(screen.getByRole("button", { name: "Rotacionar secret" }))
    expect(baseProps.onRotate).toHaveBeenCalledWith(secret)
  })

  it("opens the expiration flow even while the vault is locked", async () => {
    const expiration = {
      secret_key: "API_KEY",
      expires_at: "2026-11-01T00:00:00Z",
      days_until_expiration: 3,
      is_expired: false,
    } as never
    renderWithIntl(<SecretDetailSheet {...baseProps} expiration={expiration} />)

    await userEvent.click(screen.getByRole("button", { name: "Configurar expiração" }))
    expect(baseProps.onSetExpiration).toHaveBeenCalledWith(
      expect.objectContaining({ key: "API_KEY", expiresAt: "2026-11-01T00:00:00Z" }),
    )
  })

  it("returns focus to the trigger when closed", async () => {
    function Harness() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button onClick={() => setOpen(true)}>API_KEY row</button>
          <SecretDetailSheet {...baseProps} secretKey={open ? "API_KEY" : null} onClose={() => setOpen(false)} />
        </>
      )
    }
    renderWithIntl(<Harness />)
    const trigger = screen.getByRole("button", { name: "API_KEY row" })

    await userEvent.click(trigger)
    await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument())
    await userEvent.keyboard("{Escape}")

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    await waitFor(() => expect(trigger).toHaveFocus())
  })

  it("lists previous versions without their values, and only lets them open with the vault unlocked", async () => {
    const { unmount } = renderWithIntl(<SecretDetailSheet {...baseProps} />)
    expect(await screen.findByText(/por Bia/)).toBeInTheDocument()
    expect(screen.getByText(/Os últimos 10 valores ficam guardados, cifrados/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Revelar a versão 2" })).not.toBeInTheDocument()
    unmount()

    const onRevealVersion = jest.fn().mockResolvedValueOnce(null).mockResolvedValue("fake-old-value")
    renderWithIntl(<SecretDetailSheet {...baseProps} secret={{ key: "API_KEY", value: "now" }} onRevealVersion={onRevealVersion} />)
    // Not released (wrong password, no network): nothing shows.
    await userEvent.click(await screen.findByRole("button", { name: "Revelar a versão 2" }))
    expect(screen.queryByText("fake-old-value")).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: "Revelar a versão 2" }))
    expect(await screen.findByText("fake-old-value")).toBeInTheDocument()
    expect(onRevealVersion).toHaveBeenCalledWith("ver-2")
    await userEvent.click(screen.getByRole("button", { name: "Ocultar a versão 2" }))
    expect(screen.queryByText("fake-old-value")).not.toBeInTheDocument()
  })

  it("points to the environment that holds an inherited value instead of listing nothing", () => {
    api.listVersions.mockClear()
    renderWithIntl(<SecretDetailSheet {...baseProps} secret={{ key: "API_KEY", value: "x", inheritedFrom: "development" }} />)
    // Its deadline is set where the value is.
    expect(screen.queryByRole("button", { name: "Configurar expiração" })).not.toBeInTheDocument()
    expect(screen.getByText("Este valor vem de development. As versões anteriores ficam lá.")).toBeInTheDocument()
    expect(api.listVersions).not.toHaveBeenCalled()
  })
})
