import { describe, expect, it } from "vitest";

import { METRIC_NOTE, weeklyRanks } from "../src/lib/standings";

describe("weeklyRanks", () => {
  it("numbers distinct submitted returns 1, 2, 3", () => {
    const ranks = weeklyRanks(
      [
        { effective_return_pct: "0.05000000", missed: false },
        { effective_return_pct: "0.01000000", missed: false },
        { effective_return_pct: "-0.02000000", missed: false },
      ],
      false,
    );
    expect(ranks).toEqual([1, 2, 3]);
  });

  it("shares rank on ties (1, 1, 3 and 1, 1, 1)", () => {
    expect(
      weeklyRanks(
        [
          { effective_return_pct: "0.05000000", missed: false },
          { effective_return_pct: "0.05000000", missed: false },
          { effective_return_pct: "-0.01000000", missed: false },
        ],
        false,
      ),
    ).toEqual([1, 1, 3]);

    expect(
      weeklyRanks(
        [
          { effective_return_pct: "0.02000000", missed: false },
          { effective_return_pct: "0.02000000", missed: false },
          { effective_return_pct: "0.02000000", missed: false },
        ],
        false,
      ),
    ).toEqual([1, 1, 1]);
  });

  it("never shares 1st with missed picks when only one player submitted", () => {
    const ranks = weeklyRanks(
      [
        { effective_return_pct: "0.05000000", missed: false },
        { effective_return_pct: "0.05000000", missed: true },
        { effective_return_pct: "0.05000000", missed: true },
      ],
      false,
    );
    expect(ranks).toEqual([1, 2, 2]);
  });

  it("places a missed pick after the worst submitted pick", () => {
    const ranks = weeklyRanks(
      [
        { effective_return_pct: "0.05000000", missed: false },
        { effective_return_pct: "-0.02000000", missed: false },
        { effective_return_pct: "-0.02000000", missed: true },
      ],
      false,
    );
    expect(ranks).toEqual([1, 2, 3]);
  });

  it("returns null ranks in a void week", () => {
    const ranks = weeklyRanks(
      [
        { effective_return_pct: null, missed: true },
        { effective_return_pct: null, missed: true },
        { effective_return_pct: null, missed: true },
      ],
      true,
    );
    expect(ranks).toEqual([null, null, null]);
  });
});

describe("METRIC_NOTE", () => {
  it("provides plain-English captions for all three metrics", () => {
    expect(METRIC_NOTE.sum).toContain("worst return");
    expect(METRIC_NOTE.wins).toContain("tie");
    expect(METRIC_NOTE.value).toContain("$1");
  });
});
