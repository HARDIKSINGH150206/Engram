import { isAbstention, normQ, okfLinks, parseNote, splitCitations, wikilinks } from "./text";

describe("normQ", () => {
  it("matches the Python cache-key normalisation", () => {
    expect(normQ("  Who is the caller  and what number is he using? ")).toBe("who is the caller and what number is he using");
  });
});

describe("splitCitations", () => {
  it("turns [ep_…] into citation segments", () => {
    const s = splitCitations("He is Rahul [ep_28ac4a26c34c3c5f]. Number ep_659746a8b765edcf.");
    expect(s.filter((x) => x.kind === "cite").map((x) => (x as { id: string }).id)).toEqual(["ep_28ac4a26c34c3c5f", "ep_659746a8b765edcf"]);
    expect(s.map((x) => (x.kind === "text" ? x.text : `<${x.id}>`)).join("")).toBe("He is Rahul <ep_28ac4a26c34c3c5f>. Number <ep_659746a8b765edcf>.");
  });
  it("leaves short or malformed ids alone", () => {
    expect(splitCitations("see [ep_123]")).toEqual([{ kind: "text", text: "see [ep_123]" }]);
  });
});

describe("isAbstention", () => {
  it("detects explicit and textual abstentions", () => {
    expect(isAbstention("x", true)).toBe(true);
    expect(isAbstention("I don't know.\nThe evidence…", false)).toBe(true);
    expect(isAbstention("The caller is Rahul", false)).toBe(false);
  });
});

describe("parseNote", () => {
  const text = `---
type: Person
title: Caller
tags:
- engram
- person
sources:
- id: ep_051b89c4c6ed9b14
  resource: /sources/ep_051b89c4c6ed9b14.md
x-engram:
  id: en_6137219fa8bc401a
  namespace: scamshield
---

# Caller

- **phone**: [+91 00000 22222](/concepts/91-00000-22222.md)[^ep_814883816a9b626a]
- see [[Cyber Cell]] and [[Kaveri National Bank|KNB]]
`;
  it("reads scalar props, string lists and the engram id", () => {
    const p = parseNote(text);
    expect(p.props.type).toBe("Person");
    expect(p.props.title).toBe("Caller");
    expect(p.props.tags).toEqual(["engram", "person"]);
    expect(p.props.sources).toBeUndefined();
    expect(p.engramId).toBe("en_6137219fa8bc401a");
    expect(p.body.startsWith("\n# Caller")).toBe(true);
  });
  it("finds OKF links and wikilinks", () => {
    const p = parseNote(text);
    expect(okfLinks(p.body)).toEqual(["concepts/91-00000-22222.md"]);
    expect(wikilinks(p.body)).toEqual([
      { target: "Cyber Cell", label: "Cyber Cell" },
      { target: "Kaveri National Bank", label: "KNB" },
    ]);
  });
  it("handles notes without frontmatter", () => {
    expect(parseNote("# Hi").engramId).toBeNull();
  });
});
