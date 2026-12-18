import { describe, expect, it } from "vitest";

import type { RunningWeek, Week } from "../src/api/types";
import { type RunningPick, divergingGeometry, sortRunningPicks, todayHeadline } from "../src/lib/today";

const mkPick = (id: number, name: string, ticker: string, ret: string | null): RunningPick => ({
  participant: { id, name: name.toLowerCase(), display_name: name },
  ticker,
  start_price: ret === null ? null : "100.00",
  latest_price: ret === null ? null : "105.00",
  return_pct: ret,
  as_of: null,
  source: "live",
});

const baseRunning = (overrides: Partial<RunningWeek> = {}): RunningWeek => ({
  week: {
    id: 3,
    start_date: "2026-12-15",
    end_date: "2026-12-21",
    lock_at: "2026-12-14T21:00:00Z",
    month_key: "2026-12",
    status: "locked",
  },
  started: true,
  ended: false,
  picks: [
    mkPick(1, "Cole", "NVDA", "0.0524"),
    mkPick(2, "Jon", "MSFT", "0.0200"),
    mkPick(3, "Aditya", "AAPL", "-0.0110"),
  ],
  missing: [],
  wheel: {
    status: "spun",
    spins_at: "2026-12-14T21:00:00Z",
    ticker: "PLTR",
    pool_size: 4000,
    spun_at: "2026-12-14T21:05:00Z",
    start_price: "76.25",
    latest_price: "78.42",
    return_so_far: "0.0284",
    as_of: null,
    source: "live",
  },
  wildcard: { status: "none", rule: null, picks: [] },
  ...overrides,
});

describe("RD3 Today front-page helpers", () => {
  it("sorts running picks best return first with unpriced at the bottom", () => {
    const picks = [
      mkPick(3, "Aditya", "AAPL", "-0.0110"),
      mkPick(2, "Jon", "MSFT", null),
      mkPick(1, "Cole", "NVDA", "0.0524"),
    ];
    expect(sortRunningPicks(picks).map((p) => p.ticker)).toEqual(["NVDA", "AAPL", "MSFT"]);
  });

  it("builds dynamic headlines for leader, tie, provisional, awaiting prices, open week, and empty", () => {
    expect(todayHeadline(baseRunning(), null).headline).toBe("Cole leads Week 3 by +3.24% on NVDA");

    expect(
      todayHeadline(
        baseRunning({
          picks: [mkPick(1, "Cole", "NVDA", "0.0200"), mkPick(2, "Jon", "MSFT", "0.0200")],
        }),
        null,
      ).headline,
    ).toBe("Week 3 is tied at +2.00%");

    expect(todayHeadline(baseRunning({ ended: true }), null).headline).toBe(
      "Cole leads Week 3 provisionally on NVDA (+5.24%)",
    );

    expect(
      todayHeadline(
        baseRunning({ ended: true, picks: [mkPick(1, "Cole", "NVDA", null)] }),
        null,
      ).headline,
    ).toBe("Week 3 is awaiting final prices");

    expect(todayHeadline(baseRunning({ started: false }), null).headline).toBe(
      "Week 3 starts Tue, Dec 15 at the open",
    );

    const openWeek = {
      id: 4,
      start_date: "2026-12-22",
      end_date: "2026-12-28",
      lock_at: "2026-12-21T21:00:00Z",
      month_key: "2026-12",
      status: "open",
      picks_open_at: "2026-12-15T14:30:00Z",
      accepting_picks: true,
      picks: [],
      missing: [],
      wheel: { status: "waiting", spins_at: "2026-12-21T21:00:00Z", ticker: null, pool_size: null, spun_at: null, start_price: null, end_price: null, return_pct: null },
      wildcard: { status: "none", rule: null, picks: [] },
    } as Week;
    expect(todayHeadline(null, openWeek).headline).toBe("Picks are open for Week 4");
    expect(todayHeadline(null, null).headline).toBe("The first week opens soon");
  });

  it("centers 0% at 50% and places positive, negative, and Wheel values symmetrically", () => {
    const g = divergingGeometry([0.05, -0.02], 0.025);
    expect(g.zero).toBe(50);
    expect(g.pos(0)).toBe(50);
    expect(g.pos(0.05)).toBeGreaterThan(50);
    expect(g.pos(-0.02)).toBeLessThan(50);
    expect(g.wheelPos).not.toBeNull();
    expect(g.wheelPos!).toBeGreaterThan(50);
    expect(g.wheelPos!).toBeLessThan(g.pos(0.05));
  });
});
