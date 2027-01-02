import { act, screen, waitFor } from "@testing-library/react"

import { meApi } from "@/lib/api"
import { renderWithIntl } from "@/test/render-with-intl"
import { useAuthStore, type AuthUser } from "@/stores/auth"

import { SecurityIssuesCard } from "../security-issues-card"

jest.mock("@/lib/api", () => ({ meApi: { overview: jest.fn() } }))

const overview = (expired: unknown[] = []) => ({
  projects: [{ id: "p1", name: "auditoria-teste", environments: [], manager_count: 1 }],
  attention: { expired, expiring: [], failing_integrations: [], stale_credentials: [], pending_invites: [] },
})
const signIn = (two_factor_enabled: boolean) =>
  act(() => useAuthStore.getState().setUser({ id: "u1", two_factor_enabled } as AuthUser))

describe("SecurityIssuesCard", () => {
  it("names each serious issue and links to where it is fixed", async () => {
    jest.mocked(meApi.overview).mockResolvedValue(overview([
      { project_id: "p1", environment_id: "e1", environment_name: "development", secret_key: "API_KEY", expires_at: "" },
    ]) as never)
    signIn(false)
    renderWithIntl(<SecurityIssuesCard />)

    expect(await screen.findByText("2 problemas graves de segurança")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Ligar na conta" }).getAttribute("href")).toMatch(/\/account#two-factor$/)
    expect(screen.getByRole("link", { name: /development · API_KEY/ }).getAttribute("href")).toMatch(/secrets\?env=e1#key=API_KEY$/)
  })

  it("shows nothing when there is nothing serious", async () => {
    jest.mocked(meApi.overview).mockResolvedValue(overview() as never)
    signIn(true)
    const { container } = renderWithIntl(<SecurityIssuesCard />)

    await waitFor(() => expect(meApi.overview).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})
