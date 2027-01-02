import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { renderWithIntl } from "@/test/render-with-intl"
import settingsPtBR from "@messages/pt-BR/settings.json"
import { useRouter } from "@/i18n/navigation"
import SettingsPage from "../page"
import { peekCached, projectsApi } from "@/lib/api"
import { ApiError } from "@/lib/api/client"

const mockProject = {
  id: "project-1",
  owner_id: "user-1",
  name: "Project One",
  description: "Project description",
  current_user_role: "owner" as "owner" | "admin" | "developer" | "viewer",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
}

let mockUser: { two_factor_enabled: boolean } | null = null

jest.mock("next/navigation", () => ({
  useParams: () => ({ id: "project-1" }),
}))

jest.mock("@/lib/api", () => ({
  peekCached: jest.fn(() => ({
    id: "project-1",
    owner_id: "user-1",
    name: "Project One",
    description: "Project description",
    current_user_role: "owner",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  })),
  projectsApi: {
    get: jest.fn(() => Promise.resolve({
      id: "project-1",
      owner_id: "user-1",
      name: "Project One",
      description: "Project description",
      current_user_role: "owner",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    })),
    update: jest.fn(),
    delete: jest.fn(),
    rekeyVault: jest.fn(),
  },
  environmentsApi: { list: jest.fn() },
  vaultApi: { pull: jest.fn() },
}))

const mockPeekCached = peekCached as jest.MockedFunction<typeof peekCached>
const mockProjectsGet = projectsApi.get as jest.MockedFunction<typeof projectsApi.get>

jest.mock("@/lib/crypto", () => ({
  buildProjectVaultConfig: jest.fn(),
  checksum: jest.fn(),
  decrypt: jest.fn(),
  deriveSessionKeyFromBase64Salt: jest.fn(),
  deriveProjectEnvironmentKey: jest.fn(),
  encrypt: jest.fn(),
  unlockProjectVault: jest.fn(),
}))

jest.mock("@/stores/auth", () => ({
  useAuthStore: (selector: (state: { user: unknown }) => unknown) => selector({ user: mockUser }),
}))

jest.mock("@/components/shared/ci-tokens-panel", () => ({
  CITokensPanel: () => <div>CI Tokens panel</div>,
}))

jest.mock("@/components/shared/environments-panel", () => ({
  EnvironmentsPanel: () => <div>Environments panel</div>,
}))

jest.mock("@/components/shared/api-keys-panel", () => ({
  ApiKeysPanel: () => <div>API Keys panel</div>,
}))

jest.mock("@/components/shared/project-alert-settings", () => ({
  ProjectAlertSettings: () => <div>Project alert settings controls</div>,
}))

jest.mock("@/components/shared/permission-dialog", () => ({
  PermissionDialog: () => <div>Permission dialog</div>,
}))

describe("SettingsPage project role gate", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    mockPeekCached.mockReturnValue(mockProject)
    mockProjectsGet.mockResolvedValue(mockProject)
  })

  it.each(["owner", "admin"] as const)("renders alert settings for %s projects", async (role) => {
    const project = { ...mockProject, current_user_role: role }
    mockPeekCached.mockReturnValue(project)
    mockProjectsGet.mockResolvedValue(project)

    renderWithIntl(<SettingsPage />, { messages: { settings: settingsPtBR } })

    expect(await screen.findByText("Project alert settings controls")).toBeInTheDocument()
    expect(screen.queryByText("Configurações restritas")).not.toBeInTheDocument()
  })

  it.each(["developer", "viewer"] as const)("denies alert settings controls for %s projects", async (role) => {
    const project = { ...mockProject, current_user_role: role }
    mockPeekCached.mockReturnValue(project)
    mockProjectsGet.mockResolvedValue(project)

    renderWithIntl(<SettingsPage />, { messages: { settings: settingsPtBR } })

    await waitFor(() => expect(screen.getByText("Configurações restritas")).toBeInTheDocument())
    expect(screen.queryByText("Project alert settings controls")).not.toBeInTheDocument()
  })

  it("offers to delete the project to its owner only: an admin would just be refused", async () => {
    const project = { ...mockProject, current_user_role: "admin" as const }
    mockPeekCached.mockReturnValue(project)
    mockProjectsGet.mockResolvedValue(project)
    renderWithIntl(<SettingsPage />, { messages: { settings: settingsPtBR } })
    await screen.findByText("Project alert settings controls")
    expect(screen.queryByRole("button", { name: "Deletar projeto" })).not.toBeInTheDocument()
  })

  it("asks for the 2FA code to delete, and stays on the page when it is wrong", async () => {
    mockUser = { two_factor_enabled: true }
    const remove = jest.mocked(projectsApi.delete)
    remove.mockRejectedValueOnce(new ApiError("no", 403, { detail: { code: "TWO_FACTOR_INVALID" } })).mockResolvedValueOnce(undefined)
    renderWithIntl(<SettingsPage />, { messages: { settings: settingsPtBR } })

    await userEvent.type(await screen.findByPlaceholderText("Project One"), "Project One")
    const button = screen.getByRole("button", { name: "Deletar projeto" })
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText("Código de verificação"), "111111")
    await userEvent.click(button)
    expect(await screen.findByText(/Código inválido/)).toBeInTheDocument()
    expect(useRouter().push).not.toHaveBeenCalled()

    await userEvent.type(screen.getByLabelText("Código de verificação"), "123456")
    await userEvent.click(button)
    expect(remove.mock.calls).toEqual([["project-1", "111111"], ["project-1", "123456"]])
    await waitFor(() => expect(useRouter().push).toHaveBeenCalledWith("/projects"))
    mockUser = null
  })
})
