import { describe, expect, it } from "vitest";

import { bigMoney, compact, dateLong, errorMessage, fixed, plainPct, signedInt } from "../src/lib/format";
import type { EarningsEvent } from "../src/api/research";
import {
  earningsHour,
  growth,
  livePrice,
  margin,
  sentimentSummary,
  stockHref,
  groupEarnings,
  inWeek,
  marketState,
  movesWeek,
  quarterLabel,
  rangePosition,
  recShares,
  researchTab,
  safeUrl,
  siteLabel,
  weekdayShort,
} from "../src/lib/research";

describe("research formatting", () => {
  it("big dollar amounts", () => {
    expect(bigMoney("5040487377373.012")).toBe("$5.04T");
    expect(bigMoney("812300000000")).toBe("$812.30B");
    expect(bigMoney("45200000")).toBe("$45.20M");
    expect(bigMoney("950")).toBe("$950.00");
    expect(bigMoney(null)).toBe("—");
  });

  it("share counts", () => {
    expect(compact("46413050")).toBe("46.4M");
    expect(compact("1200")).toBe("1.2K");
    expect(compact("950")).toBe("950");
    expect(compact("-55000")).toBe("−55.0K");
  });

  it("unsigned percentages and fixed numbers", () => {
    expect(plainPct("0.003131")).toBe("0.31%");
    expect(plainPct("0.276")).toBe("27.60%");
    expect(plainPct("-0.05")).toBe("−5.00%");
    expect(fixed("37.9854")).toBe("37.99");
    expect(fixed("-0.0171")).toBe("−0.02");
    expect(fixed(null)).toBe("—");
  });

  it("signed share changes", () => {
    expect(signedInt(-55000)).toBe("−55,000");
    expect(signedInt(1200)).toBe("+1,200");
    expect(signedInt(0)).toBe("0");
    expect(signedInt(null)).toBe("—");
  });

  it("dates", () => {
    expect(dateLong("2026-11-27")).toBe("Nov 27, 2026");
  });

  it("research error codes read as plain words", () => {
    expect(errorMessage("research_not_configured")).toContain("Finnhub key");
    expect(errorMessage("research_busy")).toContain("busy");
    expect(errorMessage("unknown_ticker")).toBe("We couldn't find that stock.");
  });
});

describe("research helpers", () => {
  it("52-week position, clamped", () => {
    expect(rangePosition("243.42", "360.83", "346.85")).toBeCloseTo(0.881, 3);
    expect(rangePosition("10", "20", "25")).toBe(1);
    expect(rangePosition("10", "20", "5")).toBe(0);
    expect(rangePosition("10", "10", "10")).toBeNull();
    expect(rangePosition(null, "20", "15")).toBeNull();
  });

  it("analyst shares", () => {
    const s = recShares({ period: "2026-12-01", strong_buy: 12, buy: 21, hold: 13, sell: 3, strong_sell: 2 });
    expect([s.buy, s.hold, s.sell, s.total]).toEqual([33, 13, 5, 51]);
    expect(s.buyShare + s.holdShare + s.sellShare).toBeCloseTo(1);
    expect(recShares({ period: "x", strong_buy: 0, buy: 0, hold: 0, sell: 0, strong_sell: 0 }).buyShare).toBe(0);
  });

  it("earnings hour words", () => {
    expect(earningsHour("amc")).toBe("after the close");
    expect(earningsHour("bmo")).toBe("before the open");
    expect(earningsHour("")).toBeNull();
    expect(earningsHour(null)).toBeNull();
  });

  it("in a game week", () => {
    const w = { start_date: "2026-12-08", end_date: "2026-12-14" };
    expect(inWeek("2026-12-08", w)).toBe(true);
    expect(inWeek("2026-12-14", w)).toBe(true);
    expect(inWeek("2026-12-15", w)).toBe(false);
    expect(inWeek("2026-12-10", null)).toBe(false);
  });

  it("labels and links", () => {
    expect(quarterLabel(2026, 4)).toBe("Q4 2026");
    expect(siteLabel("https://www.apple.com/")).toBe("apple.com");
    expect(safeUrl("https://www.sec.gov/x")).toBe("https://www.sec.gov/x");
    expect(safeUrl("javascript:alert(1)")).toBeNull();
    expect(safeUrl(null)).toBeNull();
  });
});

describe("market and calendar (R3)", () => {
  it("which research tab a path is", () => {
    expect(researchTab("/research")).toBe("stocks");
    expect(researchTab("/research/AAPL")).toBe("stocks");
    expect(researchTab("/research/market")).toBe("market");
    expect(researchTab("/research/calendar")).toBe("calendar");
    expect(researchTab("/researcher")).toBeNull();
    expect(researchTab("/")).toBeNull();
  });

  it("market status pill", () => {
    expect(marketState({ is_open: true, session: "regular", holiday: null }).label).toBe("Open");
    expect(marketState({ is_open: false, session: "pre-market", holiday: null }).label).toBe("Pre-market");
    expect(marketState({ is_open: false, session: "post-market", holiday: null }).label).toBe("After hours");
    expect(marketState({ is_open: false, session: null, holiday: null }).label).toBe("Closed");
    const h = marketState({ is_open: false, session: null, holiday: "Christmas" });
    expect([h.label, h.kind, h.note]).toEqual(["Holiday", "warn", "Closed for Christmas."]);
  });

  it("earnings grouped by day, then before open / during / after close / unknown", () => {
    const e = (ticker: string, date: string, hour: string | null): EarningsEvent => ({
      ticker, name: null, date, hour, eps_estimate: null, revenue_estimate: null,
    });
    const days = groupEarnings([
      e("AVGO", "2026-12-10", "amc"),
      e("X", "2026-12-10", null),
      e("COST", "2026-12-10", "bmo"),
      e("ORCL", "2026-12-09", "amc"),
      e("Y", "2026-12-10", "weird"),
    ]);
    expect(days.map((d) => [d.date, d.count])).toEqual([["2026-12-09", 1], ["2026-12-10", 4]]);
    expect(days[1]!.hours.map((h) => [h.hour, h.events.map((x) => x.ticker)])).toEqual([
      ["bmo", ["COST"]],
      ["amc", ["AVGO"]],
      [null, ["X", "Y"]],
    ]);
  });
});

describe("earnings on game screens (R4)", () => {
  const w = { start_date: "2026-12-08", end_date: "2026-12-14" };
  it("counts only reports between the first open and the last close", () => {
    expect(movesWeek({ date: "2026-12-08", hour: "bmo" }, w)).toBe(false); // in the start price
    expect(movesWeek({ date: "2026-12-08", hour: "amc" }, w)).toBe(true);
    expect(movesWeek({ date: "2026-12-10", hour: null }, w)).toBe(true);
    expect(movesWeek({ date: "2026-12-14", hour: "bmo" }, w)).toBe(true);
    expect(movesWeek({ date: "2026-12-14", hour: "amc" }, w)).toBe(false); // after the end price
    expect(movesWeek({ date: "2026-12-07", hour: "amc" }, w)).toBe(false);
    expect(movesWeek({ date: "2026-12-15", hour: "bmo" }, w)).toBe(false);
  });

  it("weekday names", () => {
    expect(weekdayShort("2026-12-10")).toBe("Thu");
    expect(weekdayShort("2026-12-14")).toBe("Mon");
  });
});

describe("livePrice", () => {
  const quote = {
    price: "100.00",
    change: "2.00",
    change_pct: "0.0204",
    previous_close: "98.00",
    quote_time: "2026-12-04T10:58:00-05:00",
  };

  it("keeps the quote without a newer trade", () => {
    expect(livePrice(quote, undefined)).toMatchObject({ price: "100.00", change_pct: "0.0204", live: false });
    const older = { ticker: "AAPL", price: "90.00", at: "2026-12-04T10:57:00-05:00" };
    expect(livePrice(quote, older).live).toBe(false);
  });

  it("uses a newer trade, with the change against the previous close", () => {
    const t = { ticker: "AAPL", price: "102.90", at: "2026-12-04T10:59:35-05:00" };
    const r = livePrice(quote, t);
    expect(r.live).toBe(true);
    expect(r.price).toBe("102.90");
    expect(r.at).toBe(t.at);
    expect(Number(r.change)).toBeCloseTo(4.9);
    expect(Number(r.change_pct)).toBeCloseTo(0.05);
  });

  it("has no change without a previous close", () => {
    const t = { ticker: "X", price: "5", at: "2026-12-04T11:00:00-05:00" };
    expect(livePrice({ ...quote, previous_close: null, quote_time: null }, t)).toMatchObject({ price: "5", change: null, change_pct: null, live: true });
  });
});

describe("financials helpers", () => {
  it("growth and margin", () => {
    expect(growth("110", "100")).toBeCloseTo(0.1);
    expect(growth("5", null)).toBeNull();
    expect(growth("5", "-2")).toBeNull(); // from a loss: not a growth rate
    expect(margin("25", { revenue: "100" })).toBeCloseTo(0.25);
    expect(margin(null, { revenue: "100" })).toBeNull();
    expect(margin("1", { revenue: null })).toBeNull();
  });
});

describe("sentimentSummary", () => {
  it("adds up net shares and counts buying and selling months", () => {
    const s = sentimentSummary([
      { month: "2026-09-01", mspr: "85.5", change: 656705 },
      { month: "2026-10-01", mspr: "-22.7", change: -454154 },
      { month: "2026-11-01", mspr: "-100", change: -259594 },
    ]);
    expect(s).toEqual({ net: -57043, buying: 1, selling: 2 });
  });
});

describe("stockHref", () => {
  it("encodes the ticker", () => {
    expect(stockHref("BRK-B")).toBe("/research/BRK-B");
    expect(stockHref("A/B")).toBe("/research/A%2FB");
  });
});
