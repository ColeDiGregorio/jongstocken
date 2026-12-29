import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { PALETTE_PAGES, filterPaletteItems, shouldOpenOnSlash } from "../src/components/CommandPalette";
import {
  DESKTOP_NAV,
  WILDCARD_SUB,
  formatEditionDate,
  formatLockTag,
  isResearchGroup,
  isStandingsGroup,
  isWildcardGroup,
} from "../src/lib/nav";

describe("RD2 navigation & masthead helpers", () => {
  it("hides The Wheel from desktop nav and palette pages and redirects /wheel → /", () => {
    expect(DESKTOP_NAV.some((n) => n.to === "/wheel")).toBe(false);
    expect(PALETTE_PAGES.some((p) => p.to === "/wheel")).toBe(false);
    const appSrc = readFileSync(resolve(__dirname, "../src/App.tsx"), "utf8");
    expect(appSrc).toContain('path: "/wheel", element: <Navigate to="/" replace />');
  });

  it("groups Standings, Portfolios, and History under the phone Standings tab", () => {
    expect(isStandingsGroup("/standings")).toBe(true);
    expect(isStandingsGroup("/portfolios")).toBe(true);
    expect(isStandingsGroup("/history")).toBe(true);
    expect(isStandingsGroup("/history/3")).toBe(true);
    expect(isStandingsGroup("/")).toBe(false);
    expect(isStandingsGroup("/wildcard")).toBe(false);
    expect(isStandingsGroup("/research")).toBe(false);
  });

  it("puts Kalshi in the masthead and ⌘K, and under the phone Wildcard tab (KX-D10)", () => {
    expect(DESKTOP_NAV.map((n) => n.to)).toContain("/kalshi");
    expect(PALETTE_PAGES.some((p) => p.to === "/kalshi")).toBe(true);
    expect(WILDCARD_SUB.map((s) => s.to)).toEqual(["/wildcard", "/kalshi"]);
    expect(isWildcardGroup("/wildcard")).toBe(true);
    expect(isWildcardGroup("/kalshi")).toBe(true);
    expect(isWildcardGroup("/research")).toBe(false);
    expect(isStandingsGroup("/kalshi")).toBe(false);
    const appSrc = readFileSync(resolve(__dirname, "../src/App.tsx"), "utf8");
    expect(appSrc).toContain('path: "/kalshi", element: <Kalshi />');
    // The phone bottom bar stays at four tabs (RD-D5).
    const tabbar = appSrc.slice(appSrc.indexOf('<nav className="tabbar"'), appSrc.indexOf("</nav>", appSrc.indexOf('<nav className="tabbar"')));
    expect(tabbar.match(/<NavLink /g)).toHaveLength(4);
  });

  it("groups Research routes under the Research tab", () => {
    expect(isResearchGroup("/research")).toBe(true);
    expect(isResearchGroup("/research/NVDA")).toBe(true);
    expect(isResearchGroup("/research/market")).toBe(true);
    expect(isResearchGroup("/research/calendar")).toBe(true);
    expect(isResearchGroup("/rules")).toBe(false);
  });

  it("formats edition date and lock countdown tag in America/New_York", () => {
    const now = new Date("2026-12-18T16:00:00Z"); // Fri Dec 18, 11:00 AM ET
    expect(formatEditionDate(now)).toBe("Fri, Dec 18 ET");
    const locksAt = "2026-12-21T21:00:00Z"; // Mon Dec 21, 4:00 PM ET (3d 5h later)
    expect(formatLockTag(locksAt, now)).toBe("Locks Mon 4 PM · 3d 5h");
    expect(formatLockTag("2026-12-18T15:00:00Z", now)).toBeNull();
  });
});

describe("RD2 CommandPalette (⌘K)", () => {
  const watchlist = [
    { ticker: "NVDA", name: "NVIDIA Corp", added_at: "2026-12-01T00:00:00Z" },
    { ticker: "AAPL", name: "Apple Inc", added_at: "2026-12-02T00:00:00Z" },
  ];
  const hits = [
    { ticker: "NVDA", name: "NVIDIA Corp", exchange: "NASDAQ" },
    { ticker: "NVTS", name: "Navitas Semiconductor", exchange: "NASDAQ" },
  ];

  it("shows watchlist + all pages when query is empty", () => {
    const items = filterPaletteItems("", watchlist, []);
    expect(items.filter((i) => i.group === "Watchlist").map((i) => i.title)).toEqual(["NVDA", "AAPL"]);
    expect(items.filter((i) => i.group === "Pages").length).toBe(PALETTE_PAGES.length);
  });

  it("dedupes search hits already in watchlist and filters pages by keyword", () => {
    const items = filterPaletteItems("nv", watchlist, hits);
    expect(items.map((i) => `${i.group}:${i.title}`)).toEqual(["Watchlist:NVDA", "Stocks:NVTS"]);

    const pageItems = filterPaletteItems("wager", watchlist, []);
    expect(pageItems.map((i) => i.to)).toEqual(["/wildcard"]);
  });

  it("does not hijack `/` when typing in form fields", () => {
    expect(shouldOpenOnSlash({ tagName: "INPUT" })).toBe(false);
    expect(shouldOpenOnSlash({ tagName: "TEXTAREA" })).toBe(false);
    expect(shouldOpenOnSlash({ tagName: "SELECT" })).toBe(false);
    expect(shouldOpenOnSlash({ tagName: "DIV", isContentEditable: true })).toBe(false);
    expect(shouldOpenOnSlash({ tagName: "BODY" })).toBe(true);
    expect(shouldOpenOnSlash(null)).toBe(true);
  });
});
