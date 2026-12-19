import { describe, expect, it } from "vitest"

import { isPdfFile, isSupportedFile, SUPPORTED_ACCEPT } from "./supported-files"

/** Build a File whose name is the only field the helpers inspect. */
function namedFile(name: string, type = ""): File {
  return new File(["x"], name, type ? { type } : undefined)
}

describe("isSupportedFile", () => {
  it.each([
    ["doc.pdf", true],
    ["scan.png", true],
    ["photo.jpg", true],
    ["photo.jpeg", true],
    ["report.docx", true],
    ["notes.md", true],
    ["notes.markdown", true],
    ["page.html", true],
    ["page.htm", true],
    ["readme.txt", true],
  ])("accepts supported extension %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })

  it.each([
    ["scan.PNG", true],
    ["DOC.PDF", true],
    ["Notes.MD", true],
    ["Page.HTML", true],
  ])("accepts uppercase extension %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })

  it.each([
    ["archive.tar.pdf", true],
    ["my.notes.md", true],
    ["file.pdf.txt", true],
    [".hidden.pdf", true],
  ])("uses the last suffix of multi-dot name %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })

  it.each([
    ["pdf", false],
    ["txt", false],
    ["md", false],
    ["html", false],
    ["png", false],
    ["jpg", false],
    ["PDF", false],
    ["noextension", false],
  ])("rejects extensionless name %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })

  it.each([
    [".pdf", false],
    [".txt", false],
    [".md", false],
    [".html", false],
  ])("rejects leading-dot dotfile %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })

  it("rejects a trailing dot with an empty extension", () => {
    expect(isSupportedFile(namedFile("doc."))).toBe(false)
  })

  it.each([
    ["archive.zip", false],
    ["video.mp4", false],
    ["sheet.xlsx", false],
  ])("rejects unsupported extension %s -> %s", (name, expected) => {
    expect(isSupportedFile(namedFile(name))).toBe(expected)
  })
})

describe("isPdfFile", () => {
  it("accepts a .pdf filename", () => {
    expect(isPdfFile(namedFile("doc.pdf"))).toBe(true)
  })

  it("accepts an uppercase .PDF filename", () => {
    expect(isPdfFile(namedFile("SCAN.PDF"))).toBe(true)
  })

  it("accepts application/pdf even without a .pdf suffix", () => {
    expect(isPdfFile(namedFile("download", "application/pdf"))).toBe(true)
  })

  it("rejects a non-PDF filename and MIME type", () => {
    expect(isPdfFile(namedFile("photo.png", "image/png"))).toBe(false)
  })

  it("rejects an extensionless name that is not typed as PDF", () => {
    expect(isPdfFile(namedFile("pdf"))).toBe(false)
  })
})

describe("SUPPORTED_ACCEPT", () => {
  it("lists every supported extension as a dotted accept token", () => {
    expect(SUPPORTED_ACCEPT).toBe(
      ".pdf,.png,.jpg,.jpeg,.docx,.md,.markdown,.html,.htm,.txt"
    )
  })
})
