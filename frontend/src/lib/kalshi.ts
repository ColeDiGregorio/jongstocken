// The Kalshi section (context/KALSHI_PLAN.md K3): Jon's paper bets on NBA games. Display only:
// payouts, profit, the record and its totals all come from the API as decimal strings and are
// never recalculated here. What's worked out here is only wording: labels, the settled price
// on the bet's own side, which bets belong under "Tonight", and what an open bet would make if
// it wins (contracts × $1 minus its cost, in exact micro-dollars).
import type { KalshiBet, KalshiLine, KalshiRecord, KalshiStatus, KalshiTiming } from "../api/types";
import type { BadgeKind } from "../components/ui";
import { money, pct, when, whenLong } from "./format";

export const KALSHI_NAME = "Kalshi";

/** The section's first day of bets (KX-D14): history goes no earlier. */
export const KALSHI_FIRST_DAY = "2026-12-19";

/** Below this many settled bets, the record says it's too early to read much into it. */
export const FEW_BETS = 30;

const ET = "America/New_York";

/** The New York calendar day of an instant, "2026-12-28". */
export function easternDay(iso: string): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: ET,
  }).format(new Date(iso));
  return parts; // en-CA gives YYYY-MM-DD
}

/**
 * Tonight's bets: those whose game is on `day`. `/kalshi/today` also returns earlier bets
 * still waiting on a result; those stay under their own day in past bets, never here.
 */
export const tonightOnly = (bets: KalshiBet[], day: string) => bets.filter((b) => easternDay(b.starts_at) === day);

export interface GameGroup {
  key: string;
  game: string;
  starts_at: string;
  bets: KalshiBet[];
}

/** Bets grouped by game, in the API's order (by tipoff). */
export function byGame(bets: KalshiBet[]): GameGroup[] {
  const groups: GameGroup[] = [];
  const at = new Map<string, GameGroup>();
  for (const b of bets) {
    const key = `${b.game}|${easternDay(b.starts_at)}`;
    let g = at.get(key);
    if (!g) {
      g = { key, game: b.game, starts_at: b.starts_at, bets: [] };
      at.set(key, g);
      groups.push(g);
    }
    g.bets.push(b);
  }
  return groups;
}

/** Past days from every loaded page, newest first, with no bet listed twice. */
export function pastDays(pages: { days: { day: string; bets: KalshiBet[] }[] }[], today: string) {
  const seen = new Set<number>();
  const byDay = new Map<string, KalshiBet[]>();
  for (const page of pages) {
    for (const d of page.days) {
      if (d.day >= today) continue;
      const fresh = d.bets.filter((b) => !seen.has(b.id) && (seen.add(b.id), true));
      if (fresh.length) byDay.set(d.day, [...(byDay.get(d.day) ?? []), ...fresh]);
    }
  }
  return [...byDay.entries()]
    .sort(([a], [b]) => (a < b ? 1 : -1))
    .map(([day, bets]) => ({ day, bets }));
}

// ---- numbers as words ----

/** Micro-dollars from a decimal string, exactly ("0.123456" → 123456). */
function micros(v: string): number | null {
  const m = /^(-?)(\d+)(?:\.(\d{1,6}))?\d*$/.exec(v.trim());
  if (!m) return null;
  const whole = Number(m[2]) * 1_000_000 + Number((m[3] ?? "").padEnd(6, "0"));
  return m[1] ? -whole : whole;
}

/** Cents with up to two decimals, trailing zeros dropped: 500000 → "50¢", 123456 → "12.35¢". */
function centsText(u: number): string {
  const hundredths = Math.round(u / 100); // hundredths of a cent
  const whole = Math.trunc(hundredths / 100);
  const frac = Math.abs(hundredths % 100);
  if (frac === 0) return `${whole}¢`;
  return `${whole}.${String(frac).padStart(2, "0").replace(/0$/, "")}¢`;
}

/** A price per contract as cents: "0.5000" → "50¢". */
export const cents = (v: string | null | undefined) => {
  const u = v === null || v === undefined ? null : micros(v);
  return u === null ? "—" : centsText(u);
};

/**
 * What one contract of the bet's own side settled at. `settled_value` is the YES price, so a
 * NO bet's is 1 minus it: a market settled at 12.3456¢ YES paid a NO contract 87.6544¢.
 */
export function sideSettledAt(bet: Pick<KalshiBet, "side" | "settled_value">): string | null {
  if (bet.settled_value === null) return null;
  const yes = micros(bet.settled_value);
  if (yes === null) return null;
  return centsText(bet.side === "yes" ? yes : 1_000_000 - yes);
}

/** The model's chance as a whole percent: "0.53000000" → "53%". */
export function chanceText(v: string): string {
  const u = micros(v);
  return u === null ? "—" : `${Math.round(u / 10_000)}%`;
}

export const sideText = (side: "yes" | "no") => side.toUpperCase();

export const STRATEGY_LABEL = { moneyline: "Game winner", props: "Player prop" } as const;

// ---- labels ----

export interface Label {
  text: string;
  kind: BadgeKind;
  title?: string;
}

/** The bet's result badge. */
export function statusLabel(bet: Pick<KalshiBet, "status" | "side" | "settled_value">): Label {
  const s: KalshiStatus = bet.status;
  switch (s) {
    case "upcoming":
      return { text: "Upcoming", kind: "info" };
    case "awaiting_result":
      return { text: "Awaiting result", kind: "neutral", title: "Kalshi hasn't settled this market yet" };
    case "won":
      return { text: "Won", kind: "good" };
    case "lost":
      return { text: "Lost", kind: "loss" };
    case "settled_partway": {
      const at = sideSettledAt(bet);
      return {
        text: at ? `Settled at ${at}` : "Settled partway",
        kind: "warn",
        title: "Kalshi settled this market between 0 and $1. It counts in profit and loss, not in won or lost.",
      };
    }
  }
}

/**
 * The bet's timing badge, or null when there's nothing to flag. A game that hasn't started
 * is always unchecked (its start is read an hour after tipoff), so it gets no badge.
 */
export function timingLabel(bet: Pick<KalshiBet, "timing" | "status">): Label | null {
  const t: KalshiTiming = bet.timing;
  switch (t) {
    case "on_time":
      return null;
    case "late":
      return {
        text: "Late",
        kind: "loss",
        title: "The site got this bet after the game's start, so it's left out of the record.",
      };
    case "unchecked":
      if (bet.status === "upcoming") return null;
      return {
        text: "Unchecked",
        kind: "neutral",
        title: "The game's start time hasn't been checked yet. Until it is, the bet is left out of the record.",
      };
    case "imported":
      return {
        text: "Imported",
        kind: "neutral",
        title: "Added from Jon's earlier bets. These are summed on their own line, not in the record.",
      };
  }
}

/** "3 × 50¢ · $1.55" */
export const stakeText = (bet: Pick<KalshiBet, "contracts" | "price" | "cost">) =>
  `${bet.contracts} × ${cents(bet.price)} · ${money(bet.cost)}`;

/**
 * What an open bet would make if it wins: each contract pays $1, less the bet's cost (fees
 * included). "$5.83" for 10 contracts that cost $4.17; null once it has a result.
 */
export function winProfitText(bet: Pick<KalshiBet, "contracts" | "cost" | "profit">): string | null {
  if (bet.profit !== null) return null;
  const cost = micros(bet.cost);
  if (cost === null || !Number.isInteger(bet.contracts) || bet.contracts <= 0) return null;
  const u = bet.contracts * 1_000_000 - cost;
  const sign = u < 0 ? "-" : "";
  const a = Math.abs(u);
  return money(`${sign}${Math.trunc(a / 1_000_000)}.${String(a % 1_000_000).padStart(6, "0")}`);
}

/** The bet's result in dollars, from the API's own profit: "+$1.12", "−$1.55", or null. */
export const profitText = (bet: Pick<KalshiBet, "profit">) => (bet.profit === null ? null : money(bet.profit, true));

/**
 * "Last bet received 7:05 PM ET", with the date once it isn't today, so an old one can't pass
 * for this week's. Null until the api has answered: not knowing isn't "none yet".
 */
export function lastReceivedText(
  data: { last_bet_received_at: string | null } | undefined,
  now = new Date(),
): string | null {
  if (!data) return null;
  const at = data.last_bet_received_at;
  if (!at) return "No bets received yet";
  const isToday = easternDay(at) === easternDay(now.toISOString());
  return `Last bet received ${isToday ? `${when(at, now)} ET` : whenLong(at)}`;
}

// ---- the record ----

/** "4–2", plus "· 1 settled partway" when there are any. */
export function wonLost(l: KalshiLine): string {
  const base = `${l.won}–${l.lost}`;
  return l.settled_partway ? `${base} · ${l.settled_partway} settled partway` : base;
}

/** The line's detail: "6 bets · $9.40 in · +5.12%". */
export function lineMeta(l: KalshiLine): string {
  const parts = [`${l.bets} ${l.bets === 1 ? "bet" : "bets"}`, `${money(l.money_in)} in`];
  if (l.return_on_cost !== null) parts.push(pct(l.return_on_cost));
  if (l.pending) parts.push(`${l.pending} awaiting result`);
  return parts.join(" · ");
}

/** Notes under the record: how few bets it rests on, and what was left out. */
export function recordNotes(r: KalshiRecord): string[] {
  const notes: string[] = [];
  const n = r.total.bets;
  if (n === 0) notes.push("No settled bets yet, so there's no record to read.");
  else if (n < FEW_BETS) notes.push(`Based on only ${n} settled ${n === 1 ? "bet" : "bets"}: too few to read much into.`);
  const left: string[] = [];
  if (r.left_out_late) left.push(`${r.left_out_late} late`);
  if (r.left_out_unchecked) left.push(`${r.left_out_unchecked} unchecked`);
  if (left.length) {
    notes.push(
      `Left out: ${left.join(", ")}. A bet counts only if the site had it before the game's start; ` +
        "tonight's bets are unchecked until an hour after tipoff.",
    );
  }
  return notes;
}

export const IMPORTED_NOTE =
  "Jon's earlier bets, added once. They reached the site after their games, so they're kept " +
  "apart from the record. Earlier moneyline sizes weren't checked against the contracts on offer.";

/** Profit with a sign, for a record line. */
export const signedMoney = (v: string) => money(v, true);
