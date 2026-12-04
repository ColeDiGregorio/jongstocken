// Small display helpers for the Research screens. No game logic: nothing here touches picks,
// returns or standings.
import type { RecommendationMonth } from "../api/research";
import type { WeekSummary } from "../api/types";

/** Where `price` sits between the 52-week low and high, 0..1 (clamped), or null. */
export function rangePosition(low: string | null, high: string | null, price: string | null): number | null {
  if (low === null || high === null || price === null) return null;
  const lo = Number(low);
  const hi = Number(high);
  const p = Number(price);
  if (![lo, hi, p].every(Number.isFinite) || hi <= lo) return null;
  return Math.min(1, Math.max(0, (p - lo) / (hi - lo)));
}

/** Analyst counts grouped into buy / hold / sell, with shares of the total (0..1). */
export function recShares(m: RecommendationMonth) {
  const buy = m.strong_buy + m.buy;
  const hold = m.hold;
  const sell = m.sell + m.strong_sell;
  const total = buy + hold + sell;
  const share = (n: number) => (total ? n / total : 0);
  return { buy, hold, sell, total, buyShare: share(buy), holdShare: share(hold), sellShare: share(sell) };
}

const HOURS: Record<string, string> = { bmo: "before the open", amc: "after the close", dmh: "during the day" };

/** Finnhub's earnings hour code in words, or null when unknown. */
export const earningsHour = (h: string | null) => (h ? (HOURS[h] ?? null) : null);

/** True when a date (YYYY-MM-DD) falls inside a game week's first..last trading day. */
export const inWeek = (d: string, w: Pick<WeekSummary, "start_date" | "end_date"> | null | undefined) =>
  Boolean(w && d >= w.start_date && d <= w.end_date);

/** "Q4 2026". */
export const quarterLabel = (year: number, quarter: number) => (quarter ? `Q${quarter} ${year}` : String(year));

/** A website without the scheme and trailing slash: "apple.com". */
export const siteLabel = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");

/** Only http(s) links from outside data are rendered as links. */
export const safeUrl = (url: string | null | undefined) => (url && /^https?:\/\//i.test(url) ? url : null);
