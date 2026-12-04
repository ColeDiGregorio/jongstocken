import { NavLink, Outlet, createBrowserRouter, useLocation } from "react-router";
import { useEffect } from "react";

import { useMe } from "./api/hooks";
import { Avatar, Icons } from "./components/ui";
import History from "./screens/History";
import ResearchHome from "./screens/research/ResearchHome";
import Stock from "./screens/research/Stock";
import Portfolios from "./screens/Portfolios";
import Rules from "./screens/Rules";
import Standings from "./screens/Standings";
import ThisWeek from "./screens/ThisWeek";
import WeekDetail from "./screens/WeekDetail";

const NAV = [
  { to: "/", label: "This week", icon: Icons.week, end: true },
  { to: "/standings", label: "Standings", icon: Icons.standings },
  { to: "/portfolios", label: "Portfolios", icon: Icons.portfolio },
  { to: "/history", label: "History", icon: Icons.history },
];

// The Research section sits apart from the game (context/RESEARCH_PLAN.md).
const RESEARCH = [{ to: "/research", label: "Stocks", icon: Icons.research }];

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
            <NavLink key={n.to} to={n.to} className={cls}>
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
        <NavLink to="/rules" className="meta tabbar-rules">Rules</NavLink>
      </header>
      <main className="main">
        <Outlet />
      </main>
      <nav className="tabbar" aria-label="Main">
        {NAV.map((n) => (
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
      { path: "/research", element: <ResearchHome /> },
      { path: "/research/:ticker", element: <Stock /> },
      { path: "/rules", element: <Rules /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
