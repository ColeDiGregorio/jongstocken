// Pure helpers for Standings display (shared ranks on weekly results, plain-English metric notes).
import type { WeeklyResult } from "../api/types";

export type StandingsMetric = "sum" | "wins" | "value";

export const METRIC_NOTE: Record<StandingsMetric, string> = {
  sum: "Sum of each week's return (missed picks count as that week's worst return).",
  wins: "Weekly wins, ties broken by sum of weekly % (tied weeks share the win).",
  value: "Value of $1 put into every pick at its week's first open (missed picks credited with $1 in that week's worst pick).",
};

/**
 * Shared ranks (1, 1, 3) for a finalized week's already-sorted results.
 * Returns null for every row in a void week. Matches the API's sort key:
 * equal effective return and missed flag share a rank (so a missed pick never
 * shares 1st with a winner who was the only submitter).
 */
export function weeklyRanks(
  results: readonly Pick<WeeklyResult, "effective_return_pct" | "missed">[],
  isVoid: boolean,
): (number | null)[] {
  if (isVoid) return results.map(() => null);
  const out: (number | null)[] = [];
  for (let i = 0; i < results.length; i++) {
    const cur = results[i]!;
    const prev = i > 0 ? results[i - 1] : undefined;
    const tied =
      prev !== undefined &&
      prev.effective_return_pct === cur.effective_return_pct &&
      prev.missed === cur.missed;
    out.push(tied ? out[i - 1]! : i + 1);
  }
  return out;
}
