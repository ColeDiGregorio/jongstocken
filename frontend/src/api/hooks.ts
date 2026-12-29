import { useInfiniteQuery, useQueries, useQuery } from "@tanstack/react-query";

import { KALSHI_FIRST_DAY } from "../lib/kalshi";
import { api, apiOrNull } from "./client";
import type {
  KalshiHistory,
  KalshiRecord,
  KalshiToday,
  Participant,
  Portfolio,
  RunningWeek,
  StandingsTable,
  Week,
  WeekSummary,
  WeeklyStandings,
  WheelPortfolio,
  WheelScoreboard,
  WildcardSeason,
} from "./types";

const FIVE_MIN = 5 * 60_000;

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => api<Participant>("/me"), staleTime: Infinity });

export const useParticipants = () =>
  useQuery({ queryKey: ["participants"], queryFn: () => api<Participant[]>("/participants"), staleTime: Infinity });

export const useCurrentWeek = () =>
  useQuery({
    queryKey: ["weeks", "current"],
    queryFn: () => apiOrNull<Week>("/weeks/current", ["no_current_week"]),
    refetchInterval: FIVE_MIN,
  });

export const useRunningWeek = () =>
  useQuery({
    queryKey: ["weeks", "running"],
    queryFn: () => apiOrNull<RunningWeek>("/weeks/running", ["no_running_week"]),
    refetchInterval: FIVE_MIN,
  });

export const useWeeks = () => useQuery({ queryKey: ["weeks", "list"], queryFn: () => api<WeekSummary[]>("/weeks") });

export const useWeek = (id: number) =>
  useQuery({ queryKey: ["weeks", id], queryFn: () => api<Week>(`/weeks/${id}`) });

export const hasResults = (w: WeekSummary) => w.status === "final" || w.status === "void";

export const useWeekly = (id: number | null) =>
  useQuery({
    queryKey: ["standings", "weekly", id],
    queryFn: () => api<WeeklyStandings>(`/standings/weekly/${id}`),
    enabled: id !== null,
  });

export const useWeeklyMany = (weeks: WeekSummary[]) =>
  useQueries({
    queries: weeks.map((w) => ({
      queryKey: ["standings", "weekly", w.id],
      queryFn: () => api<WeeklyStandings>(`/standings/weekly/${w.id}`),
    })),
  });

export const useStandings = (period: "overall" | "monthly", month?: string) =>
  useQuery({
    queryKey: ["standings", period, month ?? null],
    queryFn: () =>
      api<StandingsTable>(period === "overall" ? "/standings/overall" : `/standings/monthly/${month}`),
    enabled: period === "overall" || Boolean(month),
  });

export const portfolioKey = (who: number | "shared") => ["portfolio", who] as const;

export const usePortfolio = (who: number | "shared" | null) =>
  useQuery({
    queryKey: portfolioKey(who ?? "shared"),
    queryFn: () => api<Portfolio>(`/portfolios/${who}`),
    enabled: who !== null,
  });

export const usePortfolios = (ids: number[]) =>
  useQueries({
    queries: ids.map((id) => ({ queryKey: portfolioKey(id), queryFn: () => api<Portfolio>(`/portfolios/${id}`) })),
  });

// ---- the Wheel (context/WHEEL_PLAN.md) ----

/** scope: "overall" or a month (YYYY-MM). */
export const useWheelScoreboard = (scope: string) =>
  useQuery({
    queryKey: ["wheel", "scoreboard", scope],
    queryFn: () => api<WheelScoreboard>(`/wheel/scoreboard?scope=${encodeURIComponent(scope)}`),
    enabled: Boolean(scope),
  });

export const useWheelPortfolio = () =>
  useQuery({ queryKey: ["wheel", "portfolio"], queryFn: () => api<WheelPortfolio>("/wheel/portfolio") });

// ---- the Wildcard (context/WILDCARD_PLAN.md) ----

export const useWildcardSeason = (year: number | null) =>
  useQuery({
    queryKey: ["wildcard", "season", year],
    queryFn: () => api<WildcardSeason>(`/wildcard/season/${year}`),
    enabled: year !== null,
  });

// ---- the Kalshi section (context/KALSHI_PLAN.md) ----

export const useKalshiToday = () =>
  useQuery({ queryKey: ["kalshi", "today"], queryFn: () => api<KalshiToday>("/kalshi/today"), refetchInterval: FIVE_MIN });

export const useKalshiRecord = () =>
  useQuery({ queryKey: ["kalshi", "record"], queryFn: () => api<KalshiRecord>("/kalshi/record"), refetchInterval: FIVE_MIN });

/**
 * Past days, two weeks a page, newest first. `today` is in the key, so the page left open past
 * midnight loads last night's bets as soon as they leave Tonight.
 */
export const useKalshiHistory = (today: string) =>
  useInfiniteQuery({
    queryKey: ["kalshi", "history", today],
    refetchInterval: FIVE_MIN,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      api<KalshiHistory>(`/kalshi/history${pageParam ? `?before=${pageParam}` : ""}`),
    getNextPageParam: (last) => (last.next_before > KALSHI_FIRST_DAY ? last.next_before : undefined),
  });
