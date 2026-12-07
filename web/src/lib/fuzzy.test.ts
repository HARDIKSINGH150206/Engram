import { fuzzy } from "./fuzzy";

it("ranks substring matches before subsequence matches and rejects non-matches", () => {
  expect(fuzzy("call", "Caller")).toBe(0);
  expect(fuzzy("cllr", "Caller")).not.toBeNull();
  expect((fuzzy("cllr", "Caller") as number) > (fuzzy("call", "Caller") as number)).toBe(true);
  expect(fuzzy("xyz", "Caller")).toBeNull();
});
