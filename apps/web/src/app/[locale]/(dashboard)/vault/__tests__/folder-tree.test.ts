import { buildFolderTree, folderPath } from "../_components/folder-tree"

const envelope = { iv: "", ciphertext: "", auth_tag: "" }
const row = (id: string, name: string | null, parentId?: string) => ({
  folder: { id, name: envelope, version: 1, created_at: "", updated_at: "" },
  name,
  parentId,
})
const paths = (rows: ReturnType<typeof row>[]) => buildFolderTree(rows).map((f) => folderPath(f) ?? f.folder.id)

describe("buildFolderTree", () => {
  it("lists parents before children, alphabetical per level, unreadable last", () => {
    expect(
      paths([row("bad", null), row("w", "Trabalho"), row("c", "Clientes", "w"), row("a", "Acme", "c"), row("b", "Bancos", "w"), row("p", "Pessoal")]),
    ).toEqual(["Pessoal", "Trabalho", "Trabalho / Bancos", "Trabalho / Clientes", "Trabalho / Clientes / Acme", "bad"])
  })

  it("a folder whose parent is gone or unreadable sits at the top level with its children", () => {
    expect(paths([row("bad", null), row("a", "A", "gone"), row("b", "B", "bad"), row("c", "C", "b")])).toEqual(["A", "B", "B / C", "bad"])
  })

  it("a loop loses no folder", () => {
    expect(paths([row("a", "A", "b"), row("b", "B", "a"), row("s", "S", "s"), row("t", "T")])).toEqual(["T", "A", "A / B", "S"])
  })
})
