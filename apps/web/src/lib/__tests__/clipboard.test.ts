import { copyWhenReady } from "../clipboard"

const write = jest.fn()
const writeText = jest.fn()

class FakeClipboardItem {
  constructor(readonly items: Record<string, Promise<Blob>>) {}
}

describe("copyWhenReady", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    Object.defineProperty(navigator, "clipboard", { value: { write, writeText }, configurable: true })
  })
  afterEach(() => {
    delete (globalThis as { ClipboardItem?: unknown }).ClipboardItem
  })

  it("starts the write at once, with the text still pending (Safari needs it inside the click)", async () => {
    Object.assign(globalThis, { ClipboardItem: FakeClipboardItem })
    let copied: Blob | undefined
    write.mockImplementation(async ([item]: FakeClipboardItem[]) => {
      copied = await item.items["text/plain"]
    })
    let release: (value: string) => void = () => {}
    const done = copyWhenReady(new Promise((resolve) => (release = resolve)))

    expect(write).toHaveBeenCalledTimes(1)
    release("fake-value")
    await done
    expect(copied?.size).toBe("fake-value".length)
    expect(writeText).not.toHaveBeenCalled()
  })

  it("rejects and copies nothing when the text is not released", async () => {
    Object.assign(globalThis, { ClipboardItem: FakeClipboardItem })
    write.mockImplementation(async ([item]: FakeClipboardItem[]) => void (await item.items["text/plain"]))
    await expect(copyWhenReady(Promise.reject(new Error("not recorded")))).rejects.toThrow("not recorded")
  })

  it("falls back to writeText without ClipboardItem", async () => {
    await copyWhenReady(Promise.resolve("fake-value"))
    expect(writeText).toHaveBeenCalledWith("fake-value")
  })
})
