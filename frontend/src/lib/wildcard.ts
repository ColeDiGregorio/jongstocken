// The Wildcard: an optional side game each week (context/WILDCARD_PLAN.md). Display only:
// returns, entry, places and points all come from the API. The one thing worked out here is
// the running week's provisional order (places so far), like the Wheel's Ahead / Behind.
import { ApiError } from "../api/client";
import type { RunningWildcardPick, WildcardPick, WildcardStatus } from "../api/types";
import { errorMessage } from "./format";

/** Its name on the site. */
export const WILDCARD_NAME = "Wildcard";

export const WAGERS = [0, 1, 2, 3, 4, 5] as const;

const MINUS = "−";

/** Points with a sign: "+5", "−2", "0". */
export const signedPoints = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : n > 0 ? `+${n}` : n < 0 ? `${MINUS}${Math.abs(n)}` : "0";

/** "Wager 3" / "Wager 1" / "No wager" for 0 (still entered). */
export const wagerText = (n: number) => (n === 0 ? "Wager 0" : `Wager ${n}`);

/** What a wager puts at stake: "win 3, lose 3 if last". */
export const stakeText = (n: number) =>
  n === 0 ? "Nothing at stake, but you still take a place" : `Win ${n} if 1st, lose ${n} if last`;

export const ORDINAL = (n: number) => {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return `${n}${s[(v - 20) % 10] ?? s[v] ?? s[0]}`;
};

const toNum = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? null : Number(v));

/**
 * Provisional places by return so far, ties sharing the higher place (1, 1, 3), at the API's
 * 8 places. Picks without a return so far get no place. Official places come from the API.
 */
export function placesSoFar(picks: Pick<RunningWildcardPick, "participant" | "return_so_far">[]): Map<number, number> {
  const scored = picks
    .map((p) => ({ id: p.participant.id, r: toNum(p.return_so_far) }))
    .filter((x): x is { id: number; r: number } => x.r !== null && Number.isFinite(x.r))
    .map((x) => ({ id: x.id, r: Math.round(x.r * 1e8) }));
  const out = new Map<number, number>();
  for (const x of scored) out.set(x.id, 1 + scored.filter((o) => o.r > x.r).length);
  return out;
}

/** Why a pick isn't entered, in words (beside a "Not entered" tag). */
export const WHY_NOT: Record<NonNullable<WildcardPick["why_not"]>, string> = {
  missed_regular_pick: "No regular pick that week",
  stopped_before_week: "Its stock stopped trading before the week",
};

export const STATUS_BADGE: Record<WildcardStatus, [string, "info" | "warn" | "good" | "neutral"]> = {
  not_drawn: ["Drawing soon", "neutral"],
  open: ["Open", "info"],
  running: ["Running", "info"],
  scoring: ["Awaiting prices", "warn"],
  scored: ["Final", "good"],
};

/** The season of a week: the year it ends in. */
export const seasonOf = (monthKey: string) => Number(monthKey.slice(0, 4));

/** The API's own words where they say more (what was seen, who has the stock). */
const OWN_WORDS = new Set(["wildcard_rule_not_met", "ticker_taken"]);

export function wildcardError(err: unknown): string {
  if (err instanceof ApiError && OWN_WORDS.has(err.code) && err.message) return err.message;
  return errorMessage(err instanceof ApiError ? err.code : undefined);
}
