import { rotationApi } from "../rotation"

it("a name from a link cannot change which route is called", async () => {
  const fetchMock = jest.fn().mockResolvedValue({ json: async () => ({}), ok: true, status: 200 })
  global.fetch = fetchMock as typeof fetch
  const name = "../../../../../auth/sessions/revoke-all?"

  await rotationApi.setExpiration("p1", "e1", name, {} as never)
  await rotationApi.deleteExpiration("p1", "e1", name)
  await rotationApi.rotateSecret("p1", "e1", name, {} as never)
  await rotationApi.getRotationHistory("p1", "e1", name)

  const paths = fetchMock.mock.calls.map(([url]) => new URL(url, "http://localhost").pathname)
  expect(paths).toHaveLength(4)
  for (const path of paths) expect(path).toMatch(/^\/api\/v1\/projects\/p1\/environments\/e1\/secrets\//)
})
