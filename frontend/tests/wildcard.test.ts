import { describe, expect, it } from "vitest";

import type { RunningWildcardPick } from "../src/api/types";
import { errorMessage } from "../src/lib/format";
import { ORDINAL, placesSoFar, seasonOf, signedPoints, stakeText } from "../src/lib/wildcard";

const p = (id: number, name: string) => ({ id, name: name.toLowerCase(), display_name: name });
const so = (id: number, r: string | null) =>
  ({ participant: p(id, `P${id}`), return_so_far: r }) as RunningWildcardPick;

describe("the Wildcard", () => {
  it("points and wagers in words", () => {
    expect(signedPoints(5)).toBe("+5");
    expect(signedPoints(-2)).toBe("−2");
    expect(signedPoints(0)).toBe("0");
    expect(signedPoints(null)).toBe("—");
    expect(stakeText(3)).toBe("Win 3 if 1st, lose 3 if last");
    expect(stakeText(0)).toBe("Nothing at stake, but you still take a place");
    expect([1, 2, 3, 4, 11, 12, 13, 21].map(ORDINAL)).toEqual(["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st"]);
  });

  it("places so far share the higher place, at 8 decimals", () => {
    const places = placesSoFar([so(1, "0.05"), so(2, "0.05000000001"), so(3, "-0.01"), so(4, null)]);
    expect([...places]).toEqual([
      [1, 1],
      [2, 1],
      [3, 3],
    ]);
    expect(placesSoFar([]).size).toBe(0);
  });

  it("season of a week and error messages", () => {
    expect(seasonOf("2027-01")).toBe(2027);
    expect(errorMessage("regular_pick_required")).toBe("Make your regular pick first.");
    expect(errorMessage("invalid_wager")).toBe("Wager a whole number of points from 0 to 5.");
  });
});

describe("Wildcard errors", () => {
  it("keeps the API's words for a rule miss and a taken stock", async () => {
    const { ApiError } = await import("../src/api/client");
    const { wildcardError } = await import("../src/lib/wildcard");
    expect(wildcardError(new ApiError(422, "wildcard_rule_not_met", "MSFT doesn't start with A."))).toBe("MSFT doesn't start with A.");
    expect(wildcardError(new ApiError(409, "regular_pick_required", "Make your regular pick for the week first."))).toBe(
      "Make your regular pick first.",
    );
    expect(wildcardError(new Error("boom"))).toBe("Something went wrong. Try again in a minute.");
  });
});
