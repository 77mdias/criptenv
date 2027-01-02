import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { auditApi, peekCached, projectsApi } from "@/lib/api"
import type { Plan } from "@/lib/api/me"
import { renderWithIntl } from "@/test/render-with-intl"

import AuditPage from "../page"

jest.mock("next/navigation", () => ({
  useParams: () => ({ id: "project-1" }),
}))

jest.mock("@/lib/api", () => ({
  peekCached: jest.fn(() => undefined),
  auditApi: { getLogs: jest.fn(() => Promise.resolve({ logs: [], total: 0, page: 1, per_page: 50 })) },
  projectsApi: { plan: jest.fn() },
  membersApi: { list: jest.fn(() => Promise.resolve({ members: [{ user_id: "u-ana", name: "Ana" }] })) },
}))

jest.mock("@/components/shared/audit-timeline", () => ({
  AuditTimeline: () => <div>timeline</div>,
}))

const mockedPlan = jest.mocked(projectsApi.plan)

function ownerPlan(days: number | null): Plan {
  return {
    id: days === null ? "unlimited" : "free",
    features: [],
    usage: {},
    limits: {
      projects: 3,
      environments_per_project: 3,
      members_per_project: 3,
      integrations_per_project: 1,
      audit_retention_days: days,
      personal_vault_items: 120,
      personal_vault_folders: 10,
    },
  }
}

describe("AuditPage history window", () => {
  it("says how far back the owner's plan shows", async () => {
    mockedPlan.mockResolvedValue(ownerPlan(7))
    renderWithIntl(<AuditPage />)

    expect(
      await screen.findByText("Mostrando os últimos 7 dias, conforme o plano do dono do projeto."),
    ).toBeInTheDocument()
    expect(mockedPlan).toHaveBeenCalledWith("project-1")
  })

  it("says nothing when the plan keeps the whole history", async () => {
    mockedPlan.mockResolvedValue(ownerPlan(null))
    renderWithIntl(<AuditPage />)

    await screen.findByText("timeline")
    expect(screen.queryByText(/Mostrando os últimos/)).not.toBeInTheDocument()
  })
})

describe("AuditPage filters", () => {
  it("filters by event type, actor, origin and period, with translated names", async () => {
    mockedPlan.mockResolvedValue(ownerPlan(null))
    const getLogs = jest.mocked(auditApi.getLogs)
    renderWithIntl(<AuditPage />)
    await screen.findByRole("option", { name: "Ana" })

    await userEvent.selectOptions(screen.getByLabelText("Tipo de evento"), "Segredo revelado")
    await userEvent.selectOptions(screen.getByLabelText("Autor"), "Ana")
    await userEvent.selectOptions(screen.getByLabelText("Período"), "Últimos 7 dias")
    await waitFor(() =>
      expect(getLogs).toHaveBeenLastCalledWith(
        "project-1",
        expect.objectContaining({ action: "secret.revealed", actor_id: "u-ana", auth_type: undefined, from: expect.any(String) }),
      ),
    )
    const from = new Date(getLogs.mock.lastCall?.[1]?.from ?? 0).getTime()
    expect(Math.round((Date.now() - from) / 86_400_000)).toBe(7)

    await userEvent.selectOptions(screen.getByLabelText("Autor"), "CI (token)")
    await waitFor(() =>
      expect(getLogs).toHaveBeenLastCalledWith(
        "project-1",
        expect.objectContaining({ actor_id: undefined, auth_type: "ci_session" }),
      ),
    )
  })

  it("keeps the next page when the cached first page expires before the click", async () => {
    mockedPlan.mockResolvedValue(ownerPlan(null))
    const getLogs = jest.mocked(auditApi.getLogs)
    const cached = jest.mocked(peekCached)
    const pageOf = (page: number) => ({ logs: [{ id: `log-${page}` }], total: 2, page, per_page: 20 }) as never
    getLogs.mockImplementation(async (_project, params) => pageOf(params?.page ?? 1))
    cached.mockReturnValue(pageOf(1))
    renderWithIntl(<AuditPage />)
    const more = await screen.findByRole("button", { name: "Carregar mais" })
    await waitFor(() => expect(getLogs).toHaveBeenCalledTimes(1))

    cached.mockReturnValue(null)
    await userEvent.click(more)
    await waitFor(() => expect(more).not.toBeInTheDocument())
    expect(getLogs.mock.calls.map(([, params]) => params?.page).slice(-2)).toEqual([1, 2])
  })
})
