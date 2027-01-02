import { act, renderHook } from "@testing-library/react"

import { secretUrl, setSecretInUrl, useSecretInUrl } from "../secret-url"

it("keeps the secret's name out of the part of the address that is sent", () => {
  const url = new URL(secretUrl("p1", "API_KEY", "e1"), "https://app.test")
  expect(url.pathname + url.search).toBe("/projects/p1/secrets?env=e1")
  expect(url.hash).toBe("#key=API_KEY")
})

it("follows the address, keeping the query and the router's history state", () => {
  window.history.replaceState({ router: "state" }, "", "/projects/p1/secrets?sync=i1")
  const entries = window.history.length
  const { result } = renderHook(() => useSecretInUrl())
  expect(result.current).toBeNull()

  act(() => setSecretInUrl("A&B=C"))
  expect(result.current).toBe("A&B=C")
  expect(window.location.search).toBe("?sync=i1")
  expect(window.history.state).toEqual({ router: "state" })
  expect(window.history.length).toBe(entries)

  act(() => setSecretInUrl(null))
  expect(result.current).toBeNull()
  expect(window.location.hash).toBe("")
})
