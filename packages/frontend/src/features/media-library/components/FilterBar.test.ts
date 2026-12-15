import { describe, expect, it } from "vitest";
import { sortDirectionOptions } from "./FilterBar";

describe("sortDirectionOptions (T-PLT-180)", () => {
  it("date sorts read as newest/oldest, desc first", () => {
    expect(sortDirectionOptions("date")).toEqual([
      { value: "desc", label: "Newest first" },
      { value: "asc", label: "Oldest first" },
    ]);
  });

  it("name sorts read as A to Z / Z to A", () => {
    expect(sortDirectionOptions("name")).toEqual([
      { value: "asc", label: "A to Z" },
      { value: "desc", label: "Z to A" },
    ]);
  });

  it("size sorts read as largest/smallest", () => {
    expect(sortDirectionOptions("size")).toEqual([
      { value: "desc", label: "Largest first" },
      { value: "asc", label: "Smallest first" },
    ]);
  });

  it("every field offers both directions with words, never arrows", () => {
    for (const field of ["date", "name", "size"] as const) {
      const opts = sortDirectionOptions(field);
      expect(opts).toHaveLength(2);
      expect(opts.map((o) => o.value).sort()).toEqual(["asc", "desc"]);
      for (const o of opts) expect(o.label).not.toMatch(/[↑↓]/);
    }
  });
});
