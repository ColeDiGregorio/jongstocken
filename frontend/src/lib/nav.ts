// Pure navigation and masthead formatting helpers (context/REDESIGN_PLAN.md §4, RD2).
import { countdown } from "./format";
import { KALSHI_NAME } from "./kalshi";
import { WILDCARD_NAME } from "./wildcard";

const ET = "America/New_York";

export const DESKTOP_NAV = [
  { to: "/", label: "Today", end: true },
  { to: "/standings", label: "Standings", end: false },
  { to: "/portfolios", label: "Portfolios", end: false },
  { to: "/history", label: "History", end: false },
  { to: "/wildcard", label: WILDCARD_NAME, end: false },
  { to: "/kalshi", label: KALSHI_NAME, end: false },
  { to: "/research", label: "Research", end: false },
] as const;

export const STANDINGS_SUB = [
  { to: "/standings", label: "Standings", end: true },
  { to: "/portfolios", label: "Portfolios", end: true },
  { to: "/history", label: "History", end: false },
] as const;

/** Phones: the Wildcard tab holds the Wildcard and Kalshi (context/KALSHI_PLAN.md KX-D10). */
export const WILDCARD_SUB = [
  { to: "/wildcard", label: WILDCARD_NAME, end: true },
  { to: "/kalshi", label: KALSHI_NAME, end: true },
] as const;

export const RESEARCH_SUB = [
  { to: "/research", tab: "stocks", label: "Stocks" },
  { to: "/research/market", tab: "market", label: "Market" },
  { to: "/research/calendar", tab: "calendar", label: "Calendar" },
] as const;

export function isStandingsGroup(pathname: string): boolean {
  return (
    pathname === "/standings" ||
    pathname.startsWith("/standings/") ||
    pathname === "/portfolios" ||
    pathname.startsWith("/portfolios/") ||
    pathname === "/history" ||
    pathname.startsWith("/history/")
  );
}

export function isWildcardGroup(pathname: string): boolean {
  return (
    pathname === "/wildcard" ||
    pathname.startsWith("/wildcard/") ||
    pathname === "/kalshi" ||
    pathname.startsWith("/kalshi/")
  );
}

export function isResearchGroup(pathname: string): boolean {
  return pathname === "/research" || pathname.startsWith("/research/");
}

export function formatEditionDate(now = new Date()): string {
  const f = new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: ET,
  });
  return `${f.format(now)} ET`;
}

export function formatLockTag(locksAt: string, now = new Date()): string | null {
  const left = countdown(locksAt, now);
  if (!left) return null;
  const d = new Date(locksAt);
  const wd = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: ET }).format(d);
  const hr = new Intl.DateTimeFormat("en-US", { hour: "numeric", timeZone: ET }).format(d);
  return `Locks ${wd} ${hr} · ${left}`;
}
