/**
 * Copies a text that is only released after some work (here: after the access is on the audit trail).
 * Safari accepts a clipboard write only if it starts inside the click, so the wait goes in the item itself.
 */
export async function copyWhenReady(text: Promise<string>): Promise<void> {
  if (typeof ClipboardItem === "undefined") {
    await navigator.clipboard.writeText(await text)
    return
  }
  await navigator.clipboard.write([
    new ClipboardItem({ "text/plain": text.then((value) => new Blob([value], { type: "text/plain" })) }),
  ])
}
