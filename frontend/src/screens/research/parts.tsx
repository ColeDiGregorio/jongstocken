// Pieces shared by the Research screens.
import { useState, type ReactNode } from "react";

import type { Freshness } from "../../api/research";
import { Badge } from "../../components/ui";
import { when } from "../../lib/format";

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
        <button type="button" className="btn small" style={{ marginTop: 12 }} onClick={() => setAll(!all)}>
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

export const ResearchFooter = () => (
  <p className="meta research-foot">
    Data from <Ext href="https://finnhub.io">Finnhub</Ext>. For research only; the game's prices and results come
    from Tiingo.
  </p>
);
