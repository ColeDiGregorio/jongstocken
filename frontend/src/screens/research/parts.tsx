// Pieces shared by the Research screens.
import { useEffect, useRef, useState, type ReactNode } from "react";

import type { EarningsEvent, Freshness, NewsItem } from "../../api/research";
import { Badge } from "../../components/ui";
import { day, when } from "../../lib/format";
import { earningsHour, safeUrl, weekdayShort } from "../../lib/research";

/** Tracks live quote ticks and returns a re-keyable flash class (`tick-up` / `tick-down`) for 700ms. */
export function useTickFlash(value: string | null | undefined, enabled = true) {
  const prev = useRef<number | null>(null);
  const [flash, setFlash] = useState<{ dir: "up" | "down" | null; seq: number }>({ dir: null, seq: 0 });
  useEffect(() => {
    if (!enabled || value === null || value === undefined || value === "") return;
    const n = Number(value);
    if (!Number.isFinite(n)) return;
    if (prev.current !== null && n !== prev.current) {
      setFlash((f) => ({ dir: n > prev.current! ? "up" : "down", seq: f.seq + 1 }));
    }
    prev.current = n;
  }, [value, enabled]);
  return flash;
}

/** Shown in a card's header when the server could only give its last answer. */
export function Fresh({ f }: { f: Freshness | undefined }) {
  if (!f?.stale) return null;
  return (
    <span className="row-wrap" style={{ gap: 6 }} title="Finnhub didn't answer, so this is the last data we had.">
      <Badge kind="warn">Out of date</Badge>
      <span className="meta">as of {when(f.as_of)}</span>
    </span>
  );
}

/** The first `n` items, with a "Show all" pill for the rest. */
export function ShowMore<T>({ items, n, children }: { items: T[]; n: number; children: (item: T) => ReactNode }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, n);
  return (
    <>
      <div className="list">{shown.map(children)}</div>
      {items.length > n && (
        <button type="button" className="btn small" style={{ marginTop: 12, alignSelf: "flex-start" }} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${items.length}`}
        </button>
      )}
    </>
  );
}

/** An outside link: new tab, no referrer. */
export const Ext = ({ href, children, className }: { href: string; children: ReactNode; className?: string }) => (
  <a href={href} target="_blank" rel="noopener noreferrer" className={className}>
    {children}
  </a>
);

/** A headline that opens in a new tab: source and time underneath. */
export const NewsRow = ({ n }: { n: NewsItem }) => (
  <Ext href={n.url} className="lrow news-row">
    <div className="lrow-body">
      <span className="lrow-title">{n.headline}</span>
      <span className="meta">{[n.source, when(n.published_at)].filter(Boolean).join(" · ")}</span>
    </div>
  </Ext>
);

/** Headlines with a safe http(s) link only. */
export const linkable = (items: NewsItem[]) => items.filter((n) => safeUrl(n.url));

/** "Earnings Thu" on a pick whose company reports during the week (game screens, R4). */
export const EarningsBadge = ({ e }: { e: EarningsEvent | undefined }) =>
  e ? (
    <span title={`Reports ${day(e.date)}${earningsHour(e.hour) ? `, ${earningsHour(e.hour)}` : ""}`}>
      <Badge kind="info">Earnings {weekdayShort(e.date)}</Badge>
    </span>
  ) : null;

/** "Reports earnings Thu Dec 10, after the close" for a hint line. */
export const earningsNote = (e: EarningsEvent) =>
  `Reports earnings ${day(e.date)}${earningsHour(e.hour) ? `, ${earningsHour(e.hour)}` : ""}`;

export const ResearchFooter = () => (
  <p className="meta research-foot">
    Data from <Ext href="https://finnhub.io">Finnhub</Ext>. For research only; the game's prices and results come
    from Tiingo.
  </p>
);
