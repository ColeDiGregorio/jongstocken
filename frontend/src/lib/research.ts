// Small display helpers for the Research screens. No game logic: nothing here touches picks,
// returns or standings.
import type {
  EarningsEvent,
  FiscalYear,
  LiveTrade,
  MarketStatus,
  Overview,
  RecommendationMonth,
  SentimentMonth,
} from "../api/research";
import type { WeekSummary } from "../api/types";

/** The Research page for a ticker (links from game screens; display only). */
export const stockHref = (ticker: string) => `/research/${encodeURIComponent(ticker)}`;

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

/** Which Research tab a path belongs to. */
export function researchTab(pathname: string): "stocks" | "market" | "calendar" | null {
  if (!/^\/research(\/|$)/i.test(pathname)) return null;
  if (/^\/research\/market\/?$/i.test(pathname)) return "market";
  if (/^\/research\/calendar\/?$/i.test(pathname)) return "calendar";
  return "stocks";
}

/** The market status pill: words, a Badge kind, and a line of detail. */
export function marketState(s: MarketStatus): { label: string; kind: "good" | "info" | "warn" | "neutral"; note: string } {
  if (s.holiday) return { label: "Holiday", kind: "warn", note: `Closed for ${s.holiday}.` };
  if (s.session === "regular" || (s.is_open && !s.session))
    return { label: "Open", kind: "good", note: "Regular trading, 9:30 AM to 4:00 PM ET." };
  if (s.session === "pre-market")
    return { label: "Pre-market", kind: "info", note: "Early trading before the 9:30 AM ET open." };
  if (s.session === "post-market")
    return { label: "After hours", kind: "info", note: "Late trading after the 4:00 PM ET close." };
  return { label: "Closed", kind: "neutral", note: "Regular trading is 9:30 AM to 4:00 PM ET on weekdays." };
}

const HOUR_ORDER = ["bmo", "dmh", "amc"];

/** Earnings grouped by day, then by hour (before open, during the day, after close, unknown). */
export function groupEarnings(events: EarningsEvent[]) {
  const days = new Map<string, Map<string, EarningsEvent[]>>();
  for (const e of events) {
    const hour = e.hour && HOUR_ORDER.includes(e.hour) ? e.hour : "";
    const byHour = days.get(e.date) ?? new Map<string, EarningsEvent[]>();
    days.set(e.date, byHour);
    byHour.set(hour, [...(byHour.get(hour) ?? []), e]);
  }
  const rank = (h: string) => (h ? HOUR_ORDER.indexOf(h) : HOUR_ORDER.length);
  return [...days.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, byHour]) => ({
      date,
      count: [...byHour.values()].reduce((n, list) => n + list.length, 0),
      hours: [...byHour.entries()]
        .sort(([a], [b]) => rank(a) - rank(b))
        .map(([hour, list]) => ({ hour: hour || null, events: list })),
    }));
}

type Span = Pick<WeekSummary, "start_date" | "end_date">;

/** True when an earnings report can move a game week's return: between the first day's open
 * (the start price) and the last day's close (the end price). Unknown hours count. */
export function movesWeek(e: Pick<EarningsEvent, "date" | "hour">, w: Span): boolean {
  if (e.date < w.start_date || e.date > w.end_date) return false;
  if (e.date === w.start_date && e.hour === "bmo") return false; // already in the open
  if (e.date === w.end_date && e.hour === "amc") return false; // after the close
  return true;
}

const WEEKDAY = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "UTC" });

/** "Thu" for 2026-12-10. */
export const weekdayShort = (d: string) => {
  const [y, m, day] = d.split("-").map(Number);
  return WEEKDAY.format(new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, day ?? 1)));
};

/** Today's price and change: the live trade when it's newer than the quote, else the quote.
 * The change is against the previous close, like the quote's own. */
export function livePrice(
  o: Pick<Overview, "price" | "change" | "change_pct" | "previous_close" | "quote_time">,
  t: LiveTrade | undefined,
): { price: string | null; change: number | string | null; change_pct: number | string | null; at: string | null; live: boolean } {
  const tradeAt = t ? Date.parse(t.at) : NaN;
  const quoteAt = o.quote_time ? Date.parse(o.quote_time) : -Infinity;
  if (!t || !(tradeAt > quoteAt)) return { price: o.price, change: o.change, change_pct: o.change_pct, at: o.quote_time, live: false };
  const prev = o.previous_close ? Number(o.previous_close) : NaN;
  const p = Number(t.price);
  const ok = Number.isFinite(prev) && prev > 0;
  return { price: t.price, change: ok ? p - prev : null, change_pct: ok ? (p - prev) / prev : null, at: t.at, live: true };
}

/** Year-over-year growth of one line between two reports, or null. */
export function growth(cur: string | null, prev: string | null): number | null {
  if (cur === null || prev === null) return null;
  const c = Number(cur);
  const p = Number(prev);
  if (!Number.isFinite(c) || !Number.isFinite(p) || p <= 0) return null;
  return (c - p) / p;
}

/** A line as a share of revenue (margins), or null. */
export function margin(line: string | null, y: Pick<FiscalYear, "revenue">): number | null {
  if (line === null || y.revenue === null || Number(y.revenue) <= 0) return null;
  return Number(line) / Number(y.revenue);
}

/** Net shares insiders bought (+) or sold (−) over the months given, and how many months
 * were net buying vs net selling. */
export function sentimentSummary(months: SentimentMonth[]) {
  return {
    net: months.reduce((sum, m) => sum + m.change, 0),
    buying: months.filter((m) => Number(m.mspr) > 0).length,
    selling: months.filter((m) => Number(m.mspr) < 0).length,
  };
}
