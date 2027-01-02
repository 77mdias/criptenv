import { peekCached, request } from "../client"
import { rotationApi } from "../rotation"

describe("api client", () => {
  beforeEach(() => {
    jest.useRealTimers()
    window.history.replaceState(null, "", "http://localhost/")
  })

  it("caches successful GET responses", async () => {
    const fetchMock = jest.fn().mockResolvedValue({
      json: async () => ({ ok: true }),
      ok: true,
      status: 200,
    })
    global.fetch = fetchMock as typeof fetch

    await expect(request("GET", "/api/test-cache")).resolves.toEqual({ ok: true })
    await expect(request("GET", "/api/test-cache")).resolves.toEqual({ ok: true })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(peekCached<{ ok: boolean }>("/api/test-cache")).toEqual({ ok: true })
  })

  it("asks the server every time for a previous value: each read is recorded there", async () => {
    const fetchMock = jest.fn().mockResolvedValue({ json: async () => ({ ciphertext: "c" }), ok: true, status: 200 })
    global.fetch = fetchMock as typeof fetch

    await rotationApi.readVersion("p1", "e1", "A/B", "v1")
    await rotationApi.readVersion("p1", "e1", "A/B", "v1")

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/secrets\/A%2FB\/versions\/v1$/)
  })

  it("throws ApiError with response detail on failed requests", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      json: async () => ({ detail: "Nope" }),
      ok: false,
      status: 403,
    }) as typeof fetch

    await expect(request("GET", "/api/forbidden")).rejects.toMatchObject({
      message: "Nope",
      status: 403,
    })
  })

  it.each([
    [{ detail: { message: "Version conflict detected", current_version: 3 } }, "Version conflict detected"],
    [{ detail: [{ msg: "field required" }] }, "Request failed: 409"],
    [null, "Request failed: 409"],
  ])("never turns an error body into [object Object]: %j", async (body, message) => {
    global.fetch = jest.fn().mockResolvedValue({ json: async () => body, ok: false, status: 409 }) as typeof fetch

    await expect(request("GET", "/api/conflict")).rejects.toMatchObject({ message, status: 409 })
  })

  it("invalidates GET cache after a mutation", async () => {
    const fetchMock = jest
      .fn()
      .mockResolvedValueOnce({
        json: async () => ({ value: 1 }),
        ok: true,
        status: 200,
      })
      .mockResolvedValueOnce({
        json: async () => ({ saved: true }),
        ok: true,
        status: 200,
      })
      .mockResolvedValueOnce({
        json: async () => ({ value: 2 }),
        ok: true,
        status: 200,
      })

    global.fetch = fetchMock as typeof fetch

    await request("GET", "/api/mutable")
    await request("POST", "/api/mutable", { value: 2 })

    expect(peekCached("/api/mutable")).toBeNull()
    await expect(request("GET", "/api/mutable")).resolves.toEqual({ value: 2 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it("does not cache stale GET responses that resolve after a mutation", async () => {
    let resolveGet: ((value: unknown) => void) | undefined
    const staleGet = new Promise((resolve) => {
      resolveGet = resolve
    })

    const fetchMock = jest
      .fn()
      .mockReturnValueOnce(staleGet)
      .mockResolvedValueOnce({
        json: async () => ({ saved: true }),
        ok: true,
        status: 200,
      })
      .mockResolvedValueOnce({
        json: async () => ({ value: "fresh" }),
        ok: true,
        status: 200,
      })

    global.fetch = fetchMock as typeof fetch

    const firstGet = request("GET", "/api/racy")
    await request("POST", "/api/racy", { value: "new" })

    resolveGet?.({
      json: async () => ({ value: "stale" }),
      ok: true,
      status: 200,
    })

    await expect(firstGet).resolves.toEqual({ value: "stale" })
    expect(peekCached("/api/racy")).toBeNull()
    await expect(request("GET", "/api/racy")).resolves.toEqual({ value: "fresh" })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })
})
