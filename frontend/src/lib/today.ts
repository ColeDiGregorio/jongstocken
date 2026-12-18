// Pure helpers for the Today broadsheet front page (context/REDESIGN_PLAN.md §5A, RD3).
import type { RunningWeek, Week } from "../api/types";
import { day, pct, range } from "./format";

export type RunningPick = RunningWeek["picks"][number];

export interface FrontHeadline {
  kicker: string;
  headline: string;
}

/** Sort running-week picks best return first; unpriced at the end, ties by participant id. */
export function sortRunningPicks(picks: readonly RunningPick[]): RunningPick[] {
  return [...picks].sort((a, b) => {
    const av = a.return_pct === null ? -Infinity : Number(a.return_pct);
    const bv = b.return_pct === null ? -Infinity : Number(b.return_pct);
    if (bv !== av) return bv - av;
    return a.participant.id - b.participant.id;
  });
}

/** Generate the Today front-page headline purely from existing /weeks/running + /weeks/current data. */
export function todayHeadline(
  running: RunningWeek | null | undefined,
  current: Week | null | undefined,
): FrontHeadline {
  if (running) {
    const wk = running.week;
    const kicker = `Week ${wk.id} · ${range(wk.start_date, wk.end_date)}`;
    if (!running.started) {
      return { kicker, headline: `Week ${wk.id} starts ${day(wk.start_date)} at the open` };
    }
    const priced = sortRunningPicks(running.picks).filter((p) => p.return_pct !== null);
    if (priced.length === 0) {
      return {
        kicker,
        headline: running.ended
          ? `Week ${wk.id} is awaiting final prices`
          : `Week ${wk.id} is underway — awaiting first prices`,
      };
    }
    const top = priced[0]!;
    const second = priced[1];
    if (second && pct(top.return_pct) === pct(second.return_pct)) {
      return { kicker, headline: `Week ${wk.id} is tied at ${pct(top.return_pct)}` };
    }
    if (running.ended) {
      return {
        kicker,
        headline: `${top.participant.display_name} leads Week ${wk.id} provisionally on ${top.ticker} (${pct(top.return_pct)})`,
      };
    }
    if (second) {
      const lead = Number(top.return_pct) - Number(second.return_pct);
      return {
        kicker,
        headline: `${top.participant.display_name} leads Week ${wk.id} by ${pct(lead)} on ${top.ticker}`,
      };
    }
    return {
      kicker,
      headline: `${top.participant.display_name} is ${pct(top.return_pct)} on ${top.ticker} in Week ${wk.id}`,
    };
  }

  if (current) {
    const kicker = `Week ${current.id} · ${range(current.start_date, current.end_date)}`;
    return {
      kicker,
      headline: current.accepting_picks
        ? `Picks are open for Week ${current.id}`
        : `Week ${current.id} is locked`,
    };
  }

  return { kicker: "Today", headline: "The first week opens soon" };
}

/** Zero-centered diverging bar geometry: 0% is always at 50%. */
export function divergingGeometry(values: readonly (number | null)[], wheelValue: number | null) {
  const nums = values.filter((v): v is number => v !== null);
  if (wheelValue !== null) nums.push(wheelValue);
  const maxAbs = Math.max(0.01, ...nums.map((v) => Math.abs(v))) * 1.12;
  const pos = (v: number) => Math.max(0, Math.min(100, 50 + (v / maxAbs) * 50));
  return {
    maxAbs,
    zero: 50,
    pos,
    wheelPos: wheelValue === null ? null : pos(wheelValue),
  };
}
