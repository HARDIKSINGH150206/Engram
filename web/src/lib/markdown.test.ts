import { prepareMarkdown } from "./markdown";

it("turns footnotes into citation links and a Sources list, and wikilinks into wiki: links", () => {
  const md = prepareMarkdown("- fact `fa_1`[^ep_814883816a9b626a]\n- see [[Cyber Cell|the cell]]\n\n[^ep_814883816a9b626a]: scam_d3 #0 (caller), 2026-11-03\n");
  expect(md).toContain("[ep_814883816a9b626a](ep:ep_814883816a9b626a)");
  expect(md).toContain("[the cell](wiki:Cyber%20Cell)");
  expect(md).toContain("## Sources\n\n- [ep_814883816a9b626a](ep:ep_814883816a9b626a) scam_d3 #0 (caller), 2026-11-03");
  expect(md).not.toContain("[^");
});
