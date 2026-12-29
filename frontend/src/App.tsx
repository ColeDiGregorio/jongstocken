import { Navigate, NavLink, Outlet, createBrowserRouter, useLocation } from "react-router";
import { useEffect, useState } from "react";

import { useCurrentWeek, useMe, useRunningWeek } from "./api/hooks";
import { CommandPalette, shouldOpenOnSlash } from "./components/CommandPalette";
import MarketStrip from "./components/MarketStrip";
import { Icons, ThemeSwitch } from "./components/ui";
import { countdown } from "./lib/format";
import {
  DESKTOP_NAV,
  RESEARCH_SUB,
  STANDINGS_SUB,
  WILDCARD_SUB,
  formatEditionDate,
  formatLockTag,
  isResearchGroup,
  isStandingsGroup,
  isWildcardGroup,
} from "./lib/nav";
import { playerColor } from "./lib/players";
import { researchTab } from "./lib/research";
import { WILDCARD_NAME } from "./lib/wildcard";
import History from "./screens/History";
import Kalshi from "./screens/Kalshi";
import Portfolios from "./screens/Portfolios";
import Rules from "./screens/Rules";
import Standings from "./screens/Standings";
import ThisWeek from "./screens/ThisWeek";
import WeekDetail from "./screens/WeekDetail";
import Wildcard from "./screens/Wildcard";
import Calendar from "./screens/research/Calendar";
import Market from "./screens/research/Market";
import ResearchHome from "./screens/research/ResearchHome";
import Stock from "./screens/research/Stock";

function useNowTick() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(t);
  }, []);
  return now;
}

function Layout() {
  const me = useMe();
  const current = useCurrentWeek();
  const running = useRunningWeek();
  const { pathname } = useLocation();
  const now = useNowTick();
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  // Global ⌘K / Ctrl+K and `/` shortcuts for Quick Jump.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      if (
        e.key === "/" &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        shouldOpenOnSlash(e.target as HTMLElement | null)
      ) {
        e.preventDefault();
        setPaletteOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const weekNum = running.data?.week.id ?? current.data?.id ?? null;
  const weekLabel = weekNum !== null ? `WK ${String(weekNum).padStart(2, "0")}` : null;
  const editionDate = formatEditionDate(now);
  const openLocksAt = current.data?.accepting_picks ? current.data.lock_at : null;
  const lockTag = openLocksAt ? formatLockTag(openLocksAt, now) : null;
  const lockShort = openLocksAt ? countdown(openLocksAt, now) : null;

  const standingsActive = isStandingsGroup(pathname);
  const researchActive = isResearchGroup(pathname);
  const wildcardActive = isWildcardGroup(pathname);
  const rTab = researchTab(pathname);
  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");

  return (
    <div className="shell">
      {/* Desktop & Tablet (>= 768px): Top Newspaper Masthead */}
      <header className="masthead-wrap">
        <div className="edition-bar">
          <div className="edition-inner">
            <span className="edition-dateline micro">
              {weekLabel ? `EDITION ${weekLabel} · ` : "EDITION · "}
              {editionDate}
            </span>
            <div className="edition-tape">
              <MarketStrip inline />
            </div>
            <div className="edition-utils">
              {me.data && (
                <span className="edition-player meta">
                  <i className="dot" style={{ background: playerColor(me.data.id) }} aria-hidden />
                  {me.data.display_name}
                </span>
              )}
              <NavLink to="/rules" className={({ isActive }) => `edition-link meta${isActive ? " active" : ""}`}>
                Rules
              </NavLink>
              <ThemeSwitch />
            </div>
          </div>
        </div>

        <div className="masthead">
          <div className="masthead-inner">
            <div className="masthead-brand-group">
              <NavLink to="/" end className="brand masthead-brand">
                <img src="/favicon.svg" alt="" />
                Jongstocken
              </NavLink>
              {lockTag && <span className="badge urgent masthead-lock">{lockTag}</span>}
            </div>

            <nav className="masthead-nav" aria-label="Main">
              {DESKTOP_NAV.map((n) => (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    (n.to === "/research" ? researchActive : isActive) ? "active" : ""
                  }
                >
                  {n.label}
                </NavLink>
              ))}
            </nav>

            <button
              type="button"
              className="btn small cmd-trigger"
              onClick={() => setPaletteOpen(true)}
              aria-label="Quick jump to ticker or page"
            >
              <span className="cmd-trigger-icon" aria-hidden>{Icons.research}</span>
              <span className="cmd-trigger-label">Jump…</span>
              <kbd className="kbd">⌘K</kbd>
            </button>
          </div>
        </div>
      </header>

      {/* Phone (< 768px): Compact Masthead (zero text links in top bar) */}
      <header className="phone-masthead">
        <div className="phone-masthead-brand">
          <NavLink to="/" end className="brand">
            <img src="/favicon.svg" alt="" />
            Jongstocken
          </NavLink>
          <span className="phone-masthead-sub micro">
            {weekLabel ? `${weekLabel} · ` : ""}
            {lockShort ? `LOCKS ${lockShort}` : editionDate}
          </span>
        </div>
        <div className="phone-masthead-actions">
          <NavLink
            to="/rules"
            className={({ isActive }) => `icon-btn${isActive ? " active" : ""}`}
            aria-label="Rules"
            title="Rules"
          >
            {Icons.rules}
          </NavLink>
          <ThemeSwitch />
        </div>
      </header>

      {/* Phone & Tablet (< 1024px): Slim Market Tape directly under the masthead */}
      <div className="tape-below">
        <MarketStrip />
      </div>

      <main className="main">
        {standingsActive && (
          <nav className="subbar phone-only" aria-label="Standings sections">
            {STANDINGS_SUB.map((s) => (
              <NavLink key={s.to} to={s.to} end={s.end} className={cls}>
                {s.label}
              </NavLink>
            ))}
          </nav>
        )}
        {wildcardActive && (
          <nav className="subbar two phone-only" aria-label="Wildcard and Kalshi">
            {WILDCARD_SUB.map((s) => (
              <NavLink key={s.to} to={s.to} end={s.end} className={cls}>
                {s.label}
              </NavLink>
            ))}
          </nav>
        )}
        {researchActive && (
          <nav className="subbar research-subbar" aria-label="Research sections">
            {RESEARCH_SUB.map((s) => (
              <NavLink key={s.to} to={s.to} className={() => (rTab === s.tab ? "active" : "")}>
                {s.label}
              </NavLink>
            ))}
          </nav>
        )}
        <Outlet />
      </main>

      {/* Quiet Colophon Footer */}
      <footer className="colophon">
        <div className="colophon-inner">
          <span className="micro">Jongstocken · America/New_York</span>
          <div className="colophon-links">
            <NavLink to="/rules" className="edition-link meta">Rules</NavLink>
            <ThemeSwitch />
          </div>
        </div>
      </footer>

      {/* Phone (< 768px): 4-Tab Sticky Bottom Bar */}
      <nav className="tabbar" aria-label="Main">
        <NavLink to="/" end className={cls}>
          {Icons.week}
          Today
        </NavLink>
        <NavLink to="/standings" className={() => (standingsActive ? "active" : "")}>
          {Icons.standings}
          Standings
        </NavLink>
        <NavLink to="/research" className={() => (researchActive ? "active" : "")}>
          {Icons.research}
          Research
        </NavLink>
        <NavLink to="/wildcard" className={() => (wildcardActive ? "active" : "")}>
          {Icons.wildcard}
          {WILDCARD_NAME}
        </NavLink>
      </nav>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}

function NotFound() {
  return (
    <div className="card">
      <p className="page-title">Page not found</p>
      <p className="meta"><NavLink to="/" className="text-link">Back to Today</NavLink></p>
    </div>
  );
}

export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <ThisWeek /> },
      { path: "/standings", element: <Standings /> },
      { path: "/portfolios", element: <Portfolios /> },
      { path: "/history", element: <History /> },
      { path: "/history/:weekId", element: <WeekDetail /> },
      { path: "/wheel", element: <Navigate to="/" replace /> },
      { path: "/wildcard", element: <Wildcard /> },
      { path: "/kalshi", element: <Kalshi /> },
      { path: "/research", element: <ResearchHome /> },
      { path: "/research/market", element: <Market /> },
      { path: "/research/calendar", element: <Calendar /> },
      { path: "/research/:ticker", element: <Stock /> },
      { path: "/rules", element: <Rules /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
