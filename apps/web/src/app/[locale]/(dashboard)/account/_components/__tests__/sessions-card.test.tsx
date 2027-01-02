import { screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import type { SessionResponse } from "@/lib/api"
import { renderWithIntl } from "@/test/render-with-intl"

import { SessionsCard } from "../sessions-card"

const session = (over: Partial<SessionResponse>): SessionResponse => ({
  id: "s1", user_id: "u1", expires_at: "2027-02-01T00:00:00Z", created_at: "2027-01-01T12:00:00Z",
  last_accessed_at: new Date().toISOString(), ip_address: "203.0.113.7", user_agent: null, client: "web", current: false, ...over,
})
const FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"

function renderCard(props: Partial<React.ComponentProps<typeof SessionsCard>>) {
  const handlers = { onRetry: jest.fn(), onRevoke: jest.fn(), onRevokeAll: jest.fn() }
  renderWithIntl(
    <SessionsCard sessions={null} loadFailed={false} revokingSessionId={null} isRevokingAll={false} {...handlers} {...props} />,
  )
  return handlers
}

describe("SessionsCard", () => {
  it("never says there are no sessions while loading or after a failure", async () => {
    renderCard({})
    expect(screen.queryByText("Nenhuma sessão ativa")).not.toBeInTheDocument()
    expect(screen.queryByText("Nenhum dispositivo conectado")).not.toBeInTheDocument()

    const { onRetry } = renderCard({ loadFailed: true })
    expect(screen.getByRole("alert")).toHaveTextContent("Não foi possível carregar as sessões")
    expect(screen.queryByText("Nenhuma sessão ativa")).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(onRetry).toHaveBeenCalled()
  })

  it("lists the current session first, identified, with device, start and last activity", () => {
    renderCard({ sessions: [session({ id: "cli", client: "cli", user_agent: "python-httpx/0.27" }), session({ current: true, user_agent: FIREFOX })] })

    const first = screen.getByText("Firefox").closest("div.flex-1") as HTMLElement
    expect(within(first).getByText("Esta sessão")).toBeInTheDocument()
    expect(first).toHaveTextContent(/iniciada em 01\/01\/2027/)
    expect(first).toHaveTextContent(/ativa /)
    expect(first.compareDocumentPosition(screen.getByText("CLI do CriptEnv"))).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
    expect(screen.getByText("2 dispositivos conectados")).toBeInTheDocument()
  })

  it("offers to end another session and to sign out of the current one", async () => {
    const other = session({ id: "other" })
    const current = session({ id: "me", current: true, user_agent: FIREFOX })
    const { onRevoke } = renderCard({ sessions: [other, current] })

    await userEvent.click(screen.getByRole("button", { name: "Encerrar" }))
    expect(onRevoke).toHaveBeenLastCalledWith(other)
    await userEvent.click(screen.getByRole("button", { name: "Sair" }))
    expect(onRevoke).toHaveBeenLastCalledWith(current)
  })
})
