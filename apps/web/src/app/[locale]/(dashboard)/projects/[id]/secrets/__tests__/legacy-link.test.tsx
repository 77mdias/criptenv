import { fireEvent, screen } from "@testing-library/react"
import { useState } from "react"

import { renderWithIntl } from "@/test/render-with-intl"

import { SecretsClient } from "../secrets-client"
import { useProjectSecrets } from "../use-project-secrets"

const replace = jest.fn()
jest.mock("../use-project-secrets", () => ({ useProjectSecrets: jest.fn() }))
jest.mock("next/navigation", () => ({
  ...jest.requireActual("next/navigation"),
  // Never changes: every navigation below is still running when the next render comes.
  useSearchParams: () => new URLSearchParams("env=e-stg&key=API_KEY&sync=i1"),
}))
jest.mock("@/i18n/navigation", () => ({
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
  usePathname: () => "/projects/p1/secrets",
  useRouter: () => ({ replace: (url: string) => replace(url) }),
}))

const setActiveEnv = jest.fn()
function load(environments: object[]) {
  jest.mocked(useProjectSecrets).mockReturnValue({
    state: {
      project: { id: "p1", current_user_role: "owner" }, environments, activeEnv: environments[0] ?? null, loading: true,
      secrets: [], visibleSecrets: [], secretsWithExpiration: [], unsetKeys: [], expirations: [], secretCounts: {},
    },
    actions: { setActiveEnv },
  } as never)
}

function Page() {
  const [count, setCount] = useState(0)
  return (
    <>
      <button onClick={() => setCount(count + 1)}>render again</button>
      <SecretsClient projectId="p1" />
    </>
  )
}

it("an old link with the environment and the secret loses both from the query, whatever loads first", () => {
  load([])
  renderWithIntl(<Page />)
  // The environments are still on the way: theirs stays for now, the name goes.
  expect(replace).toHaveBeenLastCalledWith("/projects/p1/secrets?env=e-stg&sync=i1#key=API_KEY")

  const staging = { id: "e-stg", name: "staging" }
  load([{ id: "e-dev", name: "development" }, staging])
  fireEvent.click(screen.getByText("render again"))
  expect(setActiveEnv).toHaveBeenCalledWith(staging)
  expect(replace).toHaveBeenLastCalledWith("/projects/p1/secrets?sync=i1#key=API_KEY")
})
