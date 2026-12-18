import { NavLink, Outlet, createBrowserRouter, useLocation } from "react-router";
import { useEffect } from "react";

import { useMe } from "./api/hooks";
import { Avatar, Icons, ThemeSwitch } from "./components/ui";
import MarketStrip from "./components/MarketStrip";
import History from "./screens/History";
import { researchTab } from "./lib/research";
import Calendar from "./screens/research/Calendar";
import Market from "./screens/research/Market";
import ResearchHome from "./screens/research/ResearchHome";
import Stock from "./screens/research/Stock";
import Portfolios from "./screens/Portfolios";
import Rules from "./screens/Rules";
import Standings from "./screens/Standings";
import ThisWeek from "./screens/ThisWeek";
import WeekDetail from "./screens/WeekDetail";
import Wheel from "./screens/Wheel";
import Wildcard from "./screens/Wildcard";
import { WHEEL_NAME } from "./lib/wheel";
import { WILDCARD_NAME } from "./lib/wildcard";

const NAV = [
  { to: "/", label: "This week", icon: Icons.week, end: true },
  { to: "/standings", label: "Standings", icon: Icons.standings },
  { to: "/portfolios", label: "Portfolios", icon: Icons.portfolio },
  { to: "/history", label: "History", icon: Icons.history },
  { to: "/wheel", label: WHEEL_NAME, icon: Icons.wheel, phoneTop: true },
  { to: "/wildcard", label: WILDCARD_NAME, icon: Icons.wildcard, phoneTop: true },
];

// The phone's bottom bar has room for five; the Wheel and the Wildcard sit in the phone's
// top bar instead.
const TABBAR = NAV.filter((n) => !("phoneTop" in n));
const PHONE_TOP = NAV.filter((n) => "phoneTop" in n);

// The Research section sits apart from the game (context/RESEARCH_PLAN.md).
// Stocks covers /research and every stock page, so its active state comes from researchTab.
const RESEARCH = [
  { to: "/research", tab: "stocks", label: "Stocks", icon: Icons.research },
  { to: "/research/market", tab: "market", label: "Market", icon: Icons.market },
  { to: "/research/calendar", tab: "calendar", label: "Calendar", icon: Icons.calendar },
] as const;

const Brand = () => (
  <span className="brand">
    <img src="/favicon.svg" alt="" />
    jongstocken
  </span>
);

function Layout() {
  const me = useMe();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <div className="shell">
      <nav className="sidenav" aria-label="Main">
        <Brand />
        <div className="navgroup">
          <span className="micro">Game</span>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} className={cls}>
              {n.icon}
              {n.label}
            </NavLink>
          ))}
        </div>
        <div className="navgroup">
          <span className="micro">Research</span>
          {RESEARCH.map((n) => (
            <NavLink key={n.to} to={n.to} className={() => (researchTab(pathname) === n.tab ? "active" : "")}>
              {n.icon}
              {n.label}
            </NavLink>
          ))}
        </div>
        <div className="navgroup">
          <span className="micro">About</span>
          <NavLink to="/rules" className={cls}>
            {Icons.rules}
            Rules
          </NavLink>
        </div>
        <ThemeSwitch />
        {me.data && (
          <div className="you row-wrap">
            <Avatar p={me.data} />
            <span className="stack" style={{ gap: 0 }}>
              <span className="strong">{me.data.display_name}</span>
              <span className="meta">Signed in</span>
            </span>
          </div>
        )}
      </nav>
      <header className="topbar">
        <Brand />
        <nav className="topnav" aria-label="Main">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} className={cls}>{n.label}</NavLink>
          ))}
          <NavLink to="/research" className={cls}>Research</NavLink>
          <NavLink to="/rules" className={cls}>Rules</NavLink>
        </nav>
        <div className="topbar-end">
          {PHONE_TOP.map((n) => (
            <NavLink key={n.to} to={n.to} className="meta tabbar-rules">{n.label}</NavLink>
          ))}
          <NavLink to="/rules" className="meta tabbar-rules">Rules</NavLink>
          <ThemeSwitch />
        </div>
      </header>
      <MarketStrip />
      <main className="main">
        <Outlet />
      </main>
      <nav className="tabbar" aria-label="Main">
        {TABBAR.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} className={cls}>
            {n.icon}
            {n.label}
          </NavLink>
        ))}
        <NavLink to="/research" className={cls}>
          {Icons.research}
          Research
        </NavLink>
      </nav>
    </div>
  );
}

function NotFound() {
  return (
    <div className="card">
      <p className="page-title">Page not found</p>
      <p className="meta"><NavLink to="/">Back to This week</NavLink></p>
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
      { path: "/wheel", element: <Wheel /> },
      { path: "/wildcard", element: <Wildcard /> },
      { path: "/research", element: <ResearchHome /> },
      { path: "/research/market", element: <Market /> },
      { path: "/research/calendar", element: <Calendar /> },
      { path: "/research/:ticker", element: <Stock /> },
      { path: "/rules", element: <Rules /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
