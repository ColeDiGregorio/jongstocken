import { describe, expect, it } from "vitest";

import { countdown, errorMessage, money, pct, range, sign, when, whenLong } from "../src/lib/format";

describe("format", () => {
  it("returns: sign, two decimals, real minus", () => {
    expect(pct("0.0342")).toBe("+3.42%");
    expect(pct("-0.01070000")).toBe("−1.07%");
    expect(pct("0.00001")).toBe("0.00%");
    expect(pct(null)).toBe("—");
    expect(sign("-0.00004")).toBe(0);
    expect(sign("0.02")).toBe(1);
  });

  it("money", () => {
    expect(money("1.2449")).toBe("$1.24");
    expect(money("-0.125")).toBe("−$0.13");
    expect(money("0.5", true)).toBe("+$0.50");
  });

  it("week ranges, within and across months", () => {
    expect(range("2026-12-08", "2026-12-14")).toBe("Dec 8 – 14");
    expect(range("2026-12-29", "2027-01-04")).toBe("Dec 29 – Jan 4");
  });

  it("times in New York", () => {
    const now = new Date("2026-12-10T19:30:00Z");
    expect(when("2026-12-10T13:45:00-05:00", now)).toBe("1:45 PM");
    expect(when("2026-12-09T16:00:00-05:00", now)).toBe("Wed 4:00 PM");
    expect(whenLong("2026-12-07T16:00:00-05:00")).toBe("Mon, Dec 7, 4:00 PM ET");
  });

  it("countdown", () => {
    const now = new Date("2026-12-05T12:00:00Z");
    expect(countdown("2026-12-07T21:00:00Z", now)).toBe("2d 9h");
    expect(countdown("2026-12-05T14:30:00Z", now)).toBe("2h 30m");
    expect(countdown("2026-12-05T12:00:20Z", now)).toBe("1m");
    expect(countdown("2026-12-05T11:00:00Z", now)).toBeNull();
  });

  it("error codes become messages, never raw codes", () => {
    expect(errorMessage("ticker_taken")).toMatch(/already picked/);
    expect(errorMessage("weird_code")).toBe("Something went wrong. Try again in a minute.");
  });
});
