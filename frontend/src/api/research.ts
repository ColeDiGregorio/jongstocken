// The Research section's API (backend/app/api/research.py, context/RESEARCH_PLAN.md).
// Decimals arrive as strings; returns and percentages are fractions (0.05 = 5%).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { api } from "./client";
import { movesWeek } from "../lib/research";
import type { Dec, WeekSummary } from "./types";

export interface Freshness {
  as_of: string;
  stale: boolean; // Finnhub failed; this is the last answer the server had
}

export interface SearchHit {
  ticker: string;
  name: string | null;
  exchange: string;
}

export interface RecentView {
  ticker: string;
  name: string | null;
  viewed_by: number;
  viewed_at: string;
}

export interface WatchItem {
  ticker: string;
  name: string | null;
  added_at: string;
}

export interface Overview {
  ticker: string;
  allowed: boolean;
  name: string | null;
  logo: string | null;
  industry: string | null;
  exchange: string | null;
  country: string | null;
  currency: string | null;
  website: string | null;
  ipo: string | null;
  market_cap: Dec | null;
  price: Dec | null;
  change: Dec | null;
  change_pct: Dec | null;
  open: Dec | null;
  high: Dec | null;
  low: Dec | null;
  previous_close: Dec | null;
  quote_time: string | null;
  freshness: Freshness;
}

export interface SeriesPoint {
  period: string;
  value: Dec;
}

export interface Stats {
  ticker: string;
  week52_high: Dec | null;
  week52_high_date: string | null;
  week52_low: Dec | null;
  week52_low_date: string | null;
  return_5d: Dec | null;
  return_13w: Dec | null;
  return_26w: Dec | null;
  return_52w: Dec | null;
  return_ytd: Dec | null;
  beta: Dec | null;
  pe_ttm: Dec | null;
  forward_pe: Dec | null;
  eps_ttm: Dec | null;
  dividend_yield: Dec | null;
  net_margin: Dec | null;
  revenue_growth: Dec | null;
  market_cap: Dec | null;
  avg_volume_10d: Dec | null;
  eps_quarterly: SeriesPoint[];
  freshness: Freshness;
}

export interface RecommendationMonth {
  period: string;
  strong_buy: number;
  buy: number;
  hold: number;
  sell: number;
  strong_sell: number;
}

export interface EarningsQuarter {
  period: string;
  year: number;
  quarter: number;
  estimate: Dec | null;
  actual: Dec | null;
  surprise_pct: Dec | null;
}

export interface NextEarnings {
  date: string;
  hour: string | null; // bmo, amc, dmh
  eps_estimate: Dec | null;
}

export interface Analysts {
  ticker: string;
  recommendations: RecommendationMonth[];
  earnings: EarningsQuarter[];
  next_earnings: NextEarnings | null;
  freshness: Freshness;
}

export interface NewsItem {
  headline: string;
  source: string | null;
  summary: string | null;
  url: string;
  image: string | null;
  published_at: string;
}

export interface News {
  items: NewsItem[];
  freshness: Freshness;
}

export interface Peer {
  ticker: string;
  name: string | null;
  allowed: boolean;
}

export interface Peers {
  ticker: string;
  peers: Peer[];
  freshness: Freshness;
}

export interface InsiderTrade {
  name: string;
  code: string;
  kind: string;
  shares: number | null;
  price: Dec | null;
  transaction_date: string | null;
  filing_date: string | null;
}

export interface Insiders {
  ticker: string;
  trades: InsiderTrade[];
  freshness: Freshness;
}

export interface SentimentMonth {
  month: string; // the first of the month
  mspr: Dec; // -100 (only selling) to 100 (only buying)
  change: number; // net shares insiders bought (+) or sold (-)
}

export interface InsiderSentiment {
  ticker: string;
  months: SentimentMonth[]; // oldest first, months with trades only
  freshness: Freshness;
}

/** One annual report (10-K, 20-F, 40-F) in US dollars; lines it doesn't have are null. */
export interface FiscalYear {
  year: number;
  end_date: string;
  filed: string | null;
  form: string;
  revenue: Dec | null;
  gross_profit: Dec | null;
  operating_income: Dec | null;
  net_income: Dec | null;
  eps_diluted: Dec | null;
  operating_cash_flow: Dec | null;
  capex: Dec | null;
  free_cash_flow: Dec | null;
}

export interface Financials {
  ticker: string;
  years: FiscalYear[]; // newest first, up to 4
  freshness: Freshness;
}

/** The market strip: an index (or crude oil) through the ETF that tracks it, since the free
 * Finnhub key can't quote the index itself. Price is the ETF's; the change follows the index. */
export interface IndexQuote {
  key: string; // sp500, dow, nasdaq, oil
  label: string;
  ticker: string; // the ETF: SPY, DIA, QQQ, USO
  price: Dec | null;
  change: Dec | null;
  change_pct: Dec | null;
  previous_close: Dec | null;
  quote_time: string | null;
}

export interface Indexes {
  items: IndexQuote[];
  freshness: Freshness;
}

/** The newest trade for a ticker, from Finnhub's websocket (R7). Display only. */
export interface LiveTrade {
  ticker: string;
  price: Dec;
  at: string;
}

export interface Filing {
  form: string;
  filed: string | null;
  url: string | null;
}

export interface Filings {
  ticker: string;
  filings: Filing[];
  freshness: Freshness;
}

export interface MarketStatus {
  is_open: boolean;
  session: string | null; // "pre-market", "regular", "post-market", or null when closed
  holiday: string | null;
}

export interface Market {
  status: MarketStatus;
  news: NewsItem[];
  freshness: Freshness;
}

/** A game week's Tue..Mon span (first..last) and its first and last trading day. */
export interface GameWeek {
  first: string;
  last: string;
  start_date: string;
  end_date: string;
}

export interface EarningsEvent {
  ticker: string;
  name: string | null;
  date: string;
  hour: string | null; // bmo, amc, dmh, or null
  eps_estimate: Dec | null;
  revenue_estimate: Dec | null;
}

export interface EarningsCalendar {
  first: string;
  last: string;
  events: EarningsEvent[]; // allowed stocks only, by date then hour
  freshness: Freshness;
}

export interface Ipo {
  date: string;
  name: string;
  ticker: string | null;
  exchange: string | null;
  price: string | null; // "10.00" or a range "15.00-17.00"
  shares: number | null;
  status: string | null;
}

export interface IpoCalendar {
  first: string;
  last: string;
  ipos: Ipo[];
  freshness: Freshness;
}

const HOUR = 60 * 60_000;
const path = (ticker: string, section = "") =>
  `/research/stocks/${encodeURIComponent(ticker)}${section ? `/${section}` : ""}`;

export const useSearch = (q: string) =>
  useQuery({
    queryKey: ["research", "search", q.toLowerCase()],
    queryFn: () => api<SearchHit[]>(`/research/search?q=${encodeURIComponent(q)}`),
    enabled: q.length > 0,
    staleTime: HOUR,
    placeholderData: (prev) => prev,
  });

export const useRecent = () =>
  useQuery({ queryKey: ["research", "recent"], queryFn: () => api<RecentView[]>("/research/recent") });

export function useRecordView() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ticker: string) =>
      api<RecentView>("/research/recent", { method: "POST", body: JSON.stringify({ ticker }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["research", "recent"] }),
  });
}

// The server caches Finnhub; these staleTimes just avoid asking it again on every focus.
export const useOverview = (t: string) =>
  useQuery({ queryKey: ["research", t, "overview"], queryFn: () => api<Overview>(path(t)), staleTime: 60_000 });

export const useStats = (t: string) =>
  useQuery({ queryKey: ["research", t, "stats"], queryFn: () => api<Stats>(path(t, "stats")), staleTime: HOUR });

export const useAnalysts = (t: string) =>
  useQuery({ queryKey: ["research", t, "analysts"], queryFn: () => api<Analysts>(path(t, "analysts")), staleTime: HOUR });

export const useNews = (t: string) =>
  useQuery({ queryKey: ["research", t, "news"], queryFn: () => api<News>(path(t, "news")), staleTime: 15 * 60_000 });

export const usePeers = (t: string) =>
  useQuery({ queryKey: ["research", t, "peers"], queryFn: () => api<Peers>(path(t, "peers")), staleTime: HOUR });

export const useInsiders = (t: string) =>
  useQuery({ queryKey: ["research", t, "insiders"], queryFn: () => api<Insiders>(path(t, "insiders")), staleTime: HOUR });

export const useInsiderSentiment = (t: string) =>
  useQuery({
    queryKey: ["research", t, "insider-sentiment"],
    queryFn: () => api<InsiderSentiment>(path(t, "insider-sentiment")),
    staleTime: HOUR,
  });

export const useFinancials = (t: string) =>
  useQuery({ queryKey: ["research", t, "financials"], queryFn: () => api<Financials>(path(t, "financials")), staleTime: HOUR });

export const useFilings = (t: string) =>
  useQuery({ queryKey: ["research", t, "filings"], queryFn: () => api<Filings>(path(t, "filings")), staleTime: HOUR });

export const useMarket = () =>
  useQuery({
    queryKey: ["research", "market"],
    queryFn: () => api<Market>("/research/market"),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });

/** The market strip at the top of every page. The server asks Finnhub at most once a minute
 * per ETF for the whole site; this asks the server once a minute, only while the tab is
 * visible. No retry: the strip just hides when Research is off or Finnhub fails. */
export const useIndexes = () =>
  useQuery({
    queryKey: ["research", "indexes"],
    queryFn: () => api<Indexes>("/research/indexes"),
    staleTime: 60_000,
    refetchInterval: 60_000,
    retry: false,
  });

export const useGameWeeks = () =>
  useQuery({ queryKey: ["research", "weeks"], queryFn: () => api<GameWeek[]>("/research/calendar/weeks"), staleTime: HOUR });

const span = (w: GameWeek) => `from=${w.first}&to=${w.last}`;

export const useEarningsCalendar = (w: GameWeek | undefined) =>
  useQuery({
    queryKey: ["research", "calendar", "earnings", w?.first],
    queryFn: () => api<EarningsCalendar>(`/research/calendar/earnings?${span(w!)}`),
    enabled: Boolean(w),
    staleTime: HOUR,
  });

export const useIpoCalendar = (w: GameWeek | undefined) =>
  useQuery({
    queryKey: ["research", "calendar", "ipo", w?.first],
    queryFn: () => api<IpoCalendar>(`/research/calendar/ipo?${span(w!)}`),
    enabled: Boolean(w),
    staleTime: HOUR,
  });

/** For game screens: picks' tickers → their earnings report that can move this game week's
 * return. Quietly empty when Research is off or Finnhub fails (game screens show no error). */
export function useWeekEarnings(w: Pick<WeekSummary, "start_date" | "end_date"> | null | undefined) {
  const q = useQuery({
    queryKey: ["research", "calendar", "game-week", w?.start_date, w?.end_date],
    queryFn: () => api<EarningsCalendar>(`/research/calendar/earnings?from=${w!.start_date}&to=${w!.end_date}`),
    enabled: Boolean(w),
    staleTime: HOUR,
    retry: false,
  });
  const start = w?.start_date;
  const end = w?.end_date;
  return useMemo(() => {
    const out = new Map<string, EarningsEvent>();
    if (!q.data || !start || !end) return out;
    for (const e of q.data.events)
      if (!out.has(e.ticker) && movesWeek(e, { start_date: start, end_date: end })) out.set(e.ticker, e);
    return out;
  }, [q.data, start, end]);
}

// ---- watchlist (R5): your own, at most 25; never calls Finnhub ----

export const WATCHLIST_MAX = 25;

export const useWatchlist = () =>
  useQuery({ queryKey: ["research", "watchlist"], queryFn: () => api<WatchItem[]>("/research/watchlist") });

export function useWatchToggle(ticker: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (watch: boolean) =>
      watch
        ? api<WatchItem>(`/research/watchlist/${encodeURIComponent(ticker)}`, { method: "PUT" })
        : api<null>(`/research/watchlist/${encodeURIComponent(ticker)}`, { method: "DELETE" }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["research", "watchlist"] }),
  });
}

/** Live trade prices for `tickers` while the page is visible (Server-Sent Events from
 * /research/live, which relays Finnhub's websocket). An empty map until a trade arrives,
 * and for good if Research is off or the stream fails: callers keep showing the quote. */
export function useLivePrices(tickers: readonly string[]): Map<string, LiveTrade> {
  const key = [...new Set(tickers)].sort().join(",");
  const [prices, setPrices] = useState<Map<string, LiveTrade>>(() => new Map());
  useEffect(() => {
    if (!key || typeof EventSource === "undefined") return;
    let source: EventSource | null = null;
    const open = () => {
      if (source || document.hidden) return;
      const es = new EventSource(`/api/v1/research/live?tickers=${encodeURIComponent(key)}`);
      es.onmessage = (ev) => {
        let trades: LiveTrade[];
        try {
          trades = JSON.parse(ev.data as string) as LiveTrade[];
        } catch {
          return;
        }
        setPrices((prev) => {
          const next = new Map(prev);
          for (const t of trades) next.set(t.ticker, t);
          return next;
        });
      };
      // An error answer (503, 401) closes the stream for good; a dropped one reconnects.
      es.onerror = () => {
        if (es.readyState === EventSource.CLOSED && source === es) source = null;
      };
      source = es;
    };
    const close = () => {
      source?.close();
      source = null;
    };
    const onVisibility = () => (document.hidden ? close() : open());
    open();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      close();
    };
  }, [key]);
  return prices;
}
