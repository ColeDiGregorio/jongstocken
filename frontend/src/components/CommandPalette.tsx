// Global ⌘K / Ctrl+K / `/` Quick Jump modal (context/REDESIGN_PLAN.md §4, RD-D4).
// Searches your watchlist instantly, Finnhub/allowed tickers with a 250ms debounce, and direct routes.
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";

import { type SearchHit, type WatchItem, useSearch, useWatchlist } from "../api/research";
import { stockHref } from "../lib/research";
import { Icons } from "./ui";

export interface PalettePage {
  to: string;
  label: string;
  keywords: string;
}

export const PALETTE_PAGES: readonly PalettePage[] = [
  { to: "/", label: "Today", keywords: "this week home live race pick" },
  { to: "/standings", label: "Standings", keywords: "leaderboard weekly monthly overall wins wheel" },
  { to: "/portfolios", label: "Portfolios", keywords: "holdings positions rollover shared dollars" },
  { to: "/history", label: "History", keywords: "past weeks archive results dot plot" },
  { to: "/wildcard", label: "Wildcard", keywords: "side game wager rule season points" },
  { to: "/kalshi", label: "Kalshi", keywords: "nba basketball paper bets props moneyline jon model record" },
  { to: "/research", label: "Research", keywords: "stocks watchlist lookup finnhub" },
  { to: "/research/market", label: "Market", keywords: "news headlines status open closed" },
  { to: "/research/calendar", label: "Calendar", keywords: "earnings ipos schedule" },
  { to: "/rules", label: "Rules", keywords: "how it works scoring tie missed" },
];

export interface PaletteItem {
  key: string;
  group: "Watchlist" | "Stocks" | "Pages";
  title: string;
  subtitle?: string;
  to: string;
  mono?: boolean;
}

/** Guard bare `/` shortcut so typing in an input, textarea, select or editable field isn't hijacked. */
export function shouldOpenOnSlash(target: { tagName?: string; isContentEditable?: boolean } | null): boolean {
  if (!target) return true;
  if (target.isContentEditable) return false;
  const tag = target.tagName?.toUpperCase();
  return tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT";
}

export function filterPaletteItems(
  rawQuery: string,
  watchlist: readonly WatchItem[],
  searchHits: readonly SearchHit[],
): PaletteItem[] {
  const q = rawQuery.trim().toLowerCase();
  const items: PaletteItem[] = [];
  const seenTickers = new Set<string>();

  const watchMatches = q
    ? watchlist.filter(
        (w) => w.ticker.toLowerCase().includes(q) || (w.name ?? "").toLowerCase().includes(q),
      )
    : watchlist.slice(0, 6);

  for (const w of watchMatches) {
    seenTickers.add(w.ticker.toUpperCase());
    items.push({
      key: `watch:${w.ticker}`,
      group: "Watchlist",
      title: w.ticker,
      subtitle: w.name ?? "Watchlist",
      to: stockHref(w.ticker),
      mono: true,
    });
  }

  if (q) {
    let added = 0;
    for (const h of searchHits) {
      if (seenTickers.has(h.ticker.toUpperCase())) continue;
      seenTickers.add(h.ticker.toUpperCase());
      items.push({
        key: `stock:${h.ticker}`,
        group: "Stocks",
        title: h.ticker,
        subtitle: [h.name, h.exchange].filter(Boolean).join(" · ") || undefined,
        to: stockHref(h.ticker),
        mono: true,
      });
      added++;
      if (added >= 8) break;
    }
  }

  const pageMatches = q
    ? PALETTE_PAGES.filter(
        (p) => p.label.toLowerCase().includes(q) || p.keywords.toLowerCase().includes(q) || p.to.includes(q),
      )
    : PALETTE_PAGES;

  for (const p of pageMatches) {
    items.push({
      key: `page:${p.to}`,
      group: "Pages",
      title: p.label,
      subtitle: p.to,
      to: p.to,
    });
  }

  return items;
}

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  // Reset state whenever the palette opens.
  useEffect(() => {
    if (!open) return;
    setQuery("");
    setDebounced("");
    setActive(0);
    const id = requestAnimationFrame(() => inputRef.current?.focus());
    return () => cancelAnimationFrame(id);
  }, [open]);

  // 250ms debounce for remote ticker lookup.
  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setDebounced("");
      return;
    }
    const t = setTimeout(() => setDebounced(trimmed), 250);
    return () => clearTimeout(t);
  }, [open, query]);

  const watchlist = useWatchlist();
  const search = useSearch(open ? debounced : "");

  const items = useMemo(
    () => filterPaletteItems(query, watchlist.data ?? [], search.data ?? []),
    [query, watchlist.data, search.data],
  );

  // Keep active index within bounds as results change.
  useEffect(() => {
    setActive(0);
  }, [query, items.length]);

  const jump = (to: string) => {
    onClose();
    navigate(to);
  };

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActive((i) => (items.length ? (i + 1) % items.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActive((i) => (items.length ? (i - 1 + items.length) % items.length : 0));
      } else if (e.key === "Enter" && items[active]) {
        e.preventDefault();
        jump(items[active].to);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, items, active, onClose]);

  if (!open) return null;

  let lastGroup: string | null = null;

  return createPortal(
    <div className="modal-back cmd-back" onClick={onClose}>
      <div
        className="cmd-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="Quick Jump"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="cmd-head">
          <span className="cmd-icon" aria-hidden>{Icons.research}</span>
          <input
            ref={inputRef}
            type="search"
            className="cmd-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to ticker or page…"
            aria-label="Jump to ticker or page"
            autoComplete="off"
            spellCheck={false}
          />
          <button type="button" className="btn small ghost cmd-esc" onClick={onClose} aria-label="Close">
            <kbd className="kbd">ESC</kbd>
          </button>
        </div>

        <div className="cmd-list" role="listbox" aria-label="Quick jump results">
          {items.length === 0 ? (
            <p className="cmd-empty meta">
              {search.isFetching ? "Searching tickers…" : "No matching tickers or pages."}
            </p>
          ) : (
            items.map((item, idx) => {
              const showGroup = item.group !== lastGroup;
              lastGroup = item.group;
              return (
                <div key={item.key}>
                  {showGroup && <div className="cmd-group micro">{item.group}</div>}
                  <button
                    type="button"
                    role="option"
                    aria-selected={idx === active}
                    className={`cmd-item${idx === active ? " active" : ""}`}
                    onMouseEnter={() => setActive(idx)}
                    onClick={() => jump(item.to)}
                  >
                    <span className={item.mono ? "mono strong" : "strong"}>{item.title}</span>
                    {item.subtitle && <span className="meta cmd-sub">{item.subtitle}</span>}
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div className="cmd-foot meta">
          <span><kbd className="kbd">↑</kbd> <kbd className="kbd">↓</kbd> navigate</span>
          <span><kbd className="kbd">↵</kbd> open</span>
          {search.isFetching && <span className="mono">Searching…</span>}
        </div>
      </div>
    </div>,
    document.body,
  );
}
