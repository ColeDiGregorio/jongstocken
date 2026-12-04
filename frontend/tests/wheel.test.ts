import { describe, expect, it } from "vitest";

import type { VsWheel, WeeklyResult, WeeklyStandings, WheelScoreboard } from "../src/api/types";
import { VS_TEXT, aheadOf, notComparedText, poolText, record, weekLine } from "../src/lib/wheel";

const result = (id: number, name: string, vs: VsWheel | null) =>
  ({ participant: { id, name: name.toLowerCase(), display_name: name }, vs_wheel: vs }) as WeeklyResult;

const week = (...results: WeeklyResult[]) => ({ results }) as WeeklyStandings;

describe("the Wheel", () => {
  it("pool size and record", () => {
    expect(poolText(6231)).toBe("1 of 6,231 stocks");
    expect(poolText(1)).toBe("1 of 1 stock");
    expect(poolText(null)).toBe("");
    expect(record({ beat: 7, lost: 3, tied: 0 })).toBe("7–3–0");
    expect(VS_TEXT.lost).toBe("Lost to the Wheel");
  });

  it("ahead or behind so far, at the API's 8 places", () => {
    expect(aheadOf("0.0123", "0.0100")).toBe("ahead");
    expect(aheadOf("-0.02", "0.01")).toBe("behind");
    expect(aheadOf("0.01000000", "0.01")).toBe("level");
    expect(aheadOf("0.010000001", "0.01")).toBe("level"); // past 8 places
    expect(aheadOf(null, "0.01")).toBeNull();
    expect(aheadOf("0.01", null)).toBeNull();
  });

  it("History's line: who lost to it", () => {
    expect(weekLine(week(result(1, "Cole", "beat"), result(2, "Jon", "lost"), result(3, "Aditya", "tied")))).toBe(
      "Jon lost to the Wheel",
    );
    expect(weekLine(week(result(1, "Cole", "lost"), result(2, "Jon", "beat"), result(3, "Aditya", "lost")))).toBe(
      "Cole & Aditya lost to the Wheel",
    );
    expect(weekLine(week(result(1, "Cole", "lost"), result(2, "Jon", "lost")))).toBe("The Wheel beat everyone");
    expect(weekLine(week(result(1, "Cole", "beat"), result(2, "Jon", "tied")))).toBe("Nobody lost to the Wheel");
    expect(weekLine(week(result(1, "Cole", null), result(2, "Jon", null)))).toBeNull(); // void, or no result
  });

  it("weeks left out of the scoreboard", () => {
    const w = { id: 1, start_date: "", end_date: "", lock_at: "", month_key: "", status: "final" };
    const board = (reasons: WheelScoreboard["not_compared"][number]["reason"][]) =>
      ({ not_compared: reasons.map((reason) => ({ week: w, reason })) }) as WheelScoreboard;
    expect(notComparedText(board([]))).toBeNull();
    expect(notComparedText(board(["void", "no_spin", "void"]))).toBe("Not compared: 2 void, 1 no spin");
    expect(notComparedText(board(["not_scored"]))).toBe("Not compared: 1 awaiting its result");
  });
});
