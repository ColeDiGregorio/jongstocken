// The Wheel: a random-stock benchmark (context/WHEEL_PLAN.md). Display only: every return
// and every beat / lost / tied comes from the API.
import type { VsRecord, VsWheel, WeeklyStandings, WheelScoreboard } from "../api/types";

/** Its name on the site (W-D11): change these two lines to nickname it. */
export const WHEEL_NAME = "The Wheel";
/** The same name mid-sentence: "Lost to the Wheel". */
export const WHEEL_REF = "the Wheel";

export const WHEEL_COLOR = "var(--wheel)";

/** "1 of 6,231 stocks". */
export const poolText = (n: number | null) =>
  n === null ? "" : `1 of ${n.toLocaleString("en-US")} stock${n === 1 ? "" : "s"}`;

/** "7–3–0": beat, lost, tied. */
export const record = (r: Pick<VsRecord, "beat" | "lost" | "tied">) => `${r.beat}–${r.lost}–${r.tied}`;

export const VS_TEXT: Record<VsWheel, string> = {
  beat: `Beat ${WHEEL_REF}`,
  lost: `Lost to ${WHEEL_REF}`,
  tied: `Tied ${WHEEL_REF}`,
};

const toNum = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? null : Number(v));

/**
 * Where a player stands against the Wheel in the running week: provisional, both returns so
 * far as the API gave them (rounded to 8 places, like every result). null when either is
 * missing. The official beat / lost / tied comes from the API once the week is final.
 */
export function aheadOf(player: string | null, wheel: string | null): "ahead" | "behind" | "level" | null {
  const a = toNum(player);
  const b = toNum(wheel);
  if (a === null || b === null || !Number.isFinite(a) || !Number.isFinite(b)) return null;
  const d = Math.round(a * 1e8) - Math.round(b * 1e8);
  return d > 0 ? "ahead" : d < 0 ? "behind" : "level";
}

/** One line for a finished week in History: who lost to the Wheel, if anyone. */
export function weekLine(s: WeeklyStandings): string | null {
  const compared = s.results.filter((r) => r.vs_wheel !== null);
  if (compared.length === 0) return null;
  const lost = compared.filter((r) => r.vs_wheel === "lost").map((r) => r.participant.display_name);
  if (lost.length === 0) return `Nobody lost to ${WHEEL_REF}`;
  if (lost.length === compared.length) return `${WHEEL_NAME} beat everyone`;
  return `${lost.join(" & ")} lost to ${WHEEL_REF}`;
}

const REASONS: Record<WheelScoreboard["not_compared"][number]["reason"], string> = {
  void: "void",
  no_spin: "no spin",
  sat_out: "sat out",
  not_scored: "awaiting its result",
};

/** "Not compared: 1 void, 1 no spin". */
export function notComparedText(b: WheelScoreboard): string | null {
  if (b.not_compared.length === 0) return null;
  const counts = new Map<string, number>();
  for (const n of b.not_compared) counts.set(REASONS[n.reason], (counts.get(REASONS[n.reason]) ?? 0) + 1);
  return `Not compared: ${[...counts].map(([why, n]) => `${n} ${why}`).join(", ")}`;
}
