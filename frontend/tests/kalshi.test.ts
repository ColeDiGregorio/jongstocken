import { describe, expect, it } from "vitest";

import type { KalshiBet, KalshiLine, KalshiRecord } from "../src/api/types";
import {
  IMPORTED_NOTE,
  byGame,
  cents,
  chanceText,
  easternDay,
  lastReceivedText,
  lineMeta,
  pastDays,
  profitText,
  winProfitText,
  recordNotes,
  sideSettledAt,
  statusLabel,
  timingLabel,
  tonightOnly,
  wonLost,
} from "../src/lib/kalshi";

const jon = { id: 2, name: "jon", display_name: "Jon" };

function bet(over: Partial<KalshiBet> = {}): KalshiBet {
  return {
    id: 1,
    participant: jon,
    game: "LAL@BOS",
    starts_at: "2026-12-28T19:30:00-05:00",
    strategy: "props",
    bet: "Example Player (BOS) 20+ points",
    nba_player: "Example Player",
    market: "KXNBAPTS-26DEC28LALBOS-BOSEXAMPLE20-20",
    side: "no",
    price: "0.5000",
    chance: "0.53000000",
    contracts: 3,
    cost: "1.5525",
    picked_at: "2026-12-28T17:58:00-05:00",
    received_at: "2026-12-28T18:00:00-05:00",
    status: "upcoming",
    timing: "unchecked",
    settled_value: null,
    payout: null,
    profit: null,
    ...over,
  };
}

const line = (over: Partial<KalshiLine> = {}): KalshiLine => ({
  bets: 0,
  won: 0,
  lost: 0,
  settled_partway: 0,
  money_in: "0",
  profit: "0",
  return_on_cost: null,
  pending: 0,
  ...over,
});

const record = (over: Partial<KalshiRecord> = {}): KalshiRecord => ({
  moneyline: line(),
  props: line(),
  total: line(),
  imported: line(),
  left_out_late: 0,
  left_out_unchecked: 0,
  last_bet_received_at: null,
  ...over,
});

describe("Kalshi: which bets are tonight's", () => {
  it("takes the New York day of the tipoff", () => {
    expect(easternDay("2026-12-29T00:30:00Z")).toBe("2026-12-28"); // 7:30 PM ET on the 28th
    expect(easternDay("2026-12-29T05:30:00Z")).toBe("2026-12-29");
  });

  it("leaves earlier bets still waiting on a result out of Tonight", () => {
    const earlier = bet({ id: 7, starts_at: "2026-12-27T20:30:00-05:00", status: "awaiting_result" });
    const tonight = bet({ id: 8 });
    expect(tonightOnly([earlier, tonight], "2026-12-28").map((b) => b.id)).toEqual([8]);
  });

  it("groups by game in the API's order", () => {
    const g = byGame([
      bet({ id: 1 }),
      bet({ id: 2, game: "DEN@PHX", starts_at: "2026-12-28T22:00:00-05:00" }),
      bet({ id: 3 }),
    ]);
    expect(g.map((x) => [x.game, x.bets.map((b) => b.id)])).toEqual([
      ["LAL@BOS", [1, 3]],
      ["DEN@PHX", [2]],
    ]);
  });

  it("past days never repeat a bet or show today", () => {
    const pages = [
      { days: [{ day: "2026-12-28", bets: [bet({ id: 9 })] }, { day: "2026-12-27", bets: [bet({ id: 5 })] }] },
      { days: [{ day: "2026-12-27", bets: [bet({ id: 5 }), bet({ id: 6 })] }] },
    ];
    expect(pastDays(pages, "2026-12-28").map((d) => [d.day, d.bets.map((b) => b.id)])).toEqual([
      ["2026-12-27", [5, 6]],
    ]);
  });
});

describe("Kalshi: numbers as words, from the API's strings", () => {
  it("prices and chances", () => {
    expect(cents("0.5000")).toBe("50¢");
    expect(cents("0.0700")).toBe("7¢");
    expect(cents("0.123456")).toBe("12.35¢");
    expect(chanceText("0.53000000")).toBe("53%");
    expect(chanceText("0.66")).toBe("66%");
  });

  it("profit is the API's own, with a sign", () => {
    expect(profitText(bet({ profit: "1.120000" }))).toBe("+$1.12");
    expect(profitText(bet({ profit: "-1.552500" }))).toBe("−$1.55");
    expect(profitText(bet())).toBeNull();
  });

  it("what an open bet makes if it wins: contracts × $1 less its cost, exactly", () => {
    expect(winProfitText(bet({ contracts: 10, cost: "4.1700" }))).toBe("$5.83");
    expect(winProfitText(bet({ contracts: 3, cost: "1.552500" }))).toBe("$1.45");
    expect(winProfitText(bet({ contracts: 1, cost: "0.9900" }))).toBe("$0.01");
    expect(winProfitText(bet({ contracts: 2, cost: "2.0300" }))).toBe("−$0.03");
    expect(winProfitText(bet({ contracts: 10, cost: "4.1700", profit: "5.830000" }))).toBeNull();
  });
});

describe("Kalshi: labels", () => {
  it("won, lost, waiting", () => {
    expect(statusLabel(bet({ status: "won" }))).toMatchObject({ text: "Won", kind: "good" });
    expect(statusLabel(bet({ status: "lost" }))).toMatchObject({ text: "Lost", kind: "loss" });
    expect(statusLabel(bet({ status: "awaiting_result" })).text).toBe("Awaiting result");
    expect(statusLabel(bet()).text).toBe("Upcoming");
  });

  it("a partway settlement reads on the bet's own side", () => {
    // settled_value is the YES price: 12.3456¢ YES is 87.6544¢ for a NO contract.
    const yes = bet({ status: "settled_partway", side: "yes", settled_value: "0.123456" });
    const no = bet({ status: "settled_partway", side: "no", settled_value: "0.123456" });
    expect(statusLabel(yes).text).toBe("Settled at 12.35¢");
    expect(statusLabel(no).text).toBe("Settled at 87.65¢");
    expect(statusLabel(bet({ status: "settled_partway", settled_value: "0.500000" })).text).toBe(
      "Settled at 50¢",
    );
    expect(statusLabel(yes).text).not.toMatch(/won|lost/i);
    expect(sideSettledAt(bet({ side: "no", settled_value: "1.000000" }))).toBe("0¢");
  });

  it("late and imported are flagged; on time isn't", () => {
    expect(timingLabel(bet({ timing: "late", status: "lost" }))).toMatchObject({ text: "Late" });
    expect(timingLabel(bet({ timing: "imported", status: "won" }))).toMatchObject({ text: "Imported" });
    expect(timingLabel(bet({ timing: "on_time", status: "won" }))).toBeNull();
  });

  it("unchecked before tipoff isn't flagged as a problem", () => {
    expect(timingLabel(bet({ timing: "unchecked", status: "upcoming" }))).toBeNull();
    const after = timingLabel(bet({ timing: "unchecked", status: "awaiting_result" }));
    expect(after).toMatchObject({ text: "Unchecked", kind: "neutral" });
  });
});

describe("Kalshi: last bet received", () => {
  const now = new Date("2026-12-29T01:00:00Z"); // 8:00 PM ET on the 28th
  const got = (at: string | null) => lastReceivedText({ last_bet_received_at: at }, now);

  it("says nothing until the api has answered", () => {
    expect(lastReceivedText(undefined, now)).toBeNull(); // loading or failed
    expect(got(null)).toBe("No bets received yet");
  });

  it("gives the time today and the date otherwise", () => {
    expect(got("2026-12-28T19:05:00-05:00")).toBe("Last bet received 7:05 PM ET");
    expect(got("2026-12-13T19:05:00-05:00")).toBe("Last bet received Sun, Dec 13, 7:05 PM ET");
  });
});

describe("Kalshi: the record's text", () => {
  it("won–lost and the line's detail come straight from the API", () => {
    const l = line({ bets: 3, won: 1, lost: 1, settled_partway: 1, money_in: "5.3018", profit: "-1.807976", return_on_cost: "-0.3410", pending: 2 });
    expect(wonLost(l)).toBe("1–1 · 1 settled partway");
    expect(lineMeta(l)).toBe("3 bets · $5.30 in · −34.10% · 2 awaiting result");
    expect(lineMeta(line({ bets: 1, won: 1, money_in: "1.8800", profit: "1.12", return_on_cost: "0.5957" }))).toBe(
      "1 bet · $1.88 in · +59.57%",
    );
  });

  it("no return before any result", () => {
    expect(lineMeta(line())).toBe("0 bets · $0.00 in");
  });

  it("says when there's nothing yet, or only a few bets", () => {
    expect(recordNotes(record())).toEqual(["No settled bets yet, so there's no record to read."]);
    expect(recordNotes(record({ total: line({ bets: 3 }) }))[0]).toBe(
      "Based on only 3 settled bets: too few to read much into.",
    );
    expect(recordNotes(record({ total: line({ bets: 1 }) }))[0]).toContain("only 1 settled bet:");
    expect(recordNotes(record({ total: line({ bets: 30 }) }))).toEqual([]);
  });

  it("says how many bets were left out as late or unchecked", () => {
    const notes = recordNotes(record({ total: line({ bets: 40 }), left_out_late: 1, left_out_unchecked: 3 }));
    expect(notes).toHaveLength(1);
    expect(notes[0]).toMatch(/^Left out: 1 late, 3 unchecked\./);
  });

  it("the imported note mentions the earlier moneyline sizes", () => {
    expect(IMPORTED_NOTE).toContain("kept apart from the record");
    expect(IMPORTED_NOTE).toContain("moneyline sizes weren't checked");
  });
});
