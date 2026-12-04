// /research: find a stock, your own watchlist, and what the three of you looked at lately
// (shared).
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { useMe, useParticipants } from "../../api/hooks";
import {
  WATCHLIST_MAX,
  useGameWeeks,
  useLivePrices,
  useOverview,
  useRecent,
  useSearch,
  useWatchlist,
  useWeekEarnings,
  type EarningsEvent,
  type LiveTrade,
  type WatchItem,
} from "../../api/research";
import { Card, Empty, ErrorNote, Monogram, Return, Row, Skeleton, SkeletonRows } from "../../components/ui";
import { price, when } from "../../lib/format";
import { livePrice } from "../../lib/research";
import { EarningsBadge, ResearchFooter, ResearchTabs } from "./parts";

export default function ResearchHome() {
  return (
    <>
      <ResearchTabs />
      <div className="page-head">
        <h1 className="page-title">Research</h1>
      </div>
      <div className="grid">
        <div className="grid split">
          <SearchCard />
          <WatchlistCard />
        </div>
        <RecentCard />
      </div>
      <ResearchFooter />
    </>
  );
}

function useDebounced(value: string, ms: number) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

function SearchCard() {
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), 250);
  const hits = useSearch(q);
  const navigate = useNavigate();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const typed = text.trim();
    if (!typed) return;
    const first = hits.data?.[0];
    // Enter opens the top hit, or the typed ticker itself (it may not be an allowed stock).
    navigate(`/research/${encodeURIComponent(first && q === typed ? first.ticker : typed.toUpperCase())}`);
  };

  return (
    <Card label="Find a stock">
      <form onSubmit={submit} role="search">
        <label className="sr-only" htmlFor="research-q">Ticker or company name</label>
        <input
          id="research-q"
          className="input plain"
          placeholder="Ticker or company name"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </form>
      <div style={{ marginTop: 8 }}>
        {!q ? (
          <p className="meta" style={{ margin: "8px 0 0" }}>
            Search lists allowed stocks only. Type any ticker and press Enter to look up one that isn't.
          </p>
        ) : hits.isPending ? (
          <SkeletonRows n={3} />
        ) : hits.isError ? (
          <ErrorNote error={hits.error} retry={() => hits.refetch()} />
        ) : hits.data.length === 0 ? (
          <Empty>No allowed stock matches “{q}”. Press Enter to look up {q.toUpperCase()} anyway.</Empty>
        ) : (
          <div className="list">
            {hits.data.map((h) => (
              <Row
                key={h.ticker}
                href={`/research/${encodeURIComponent(h.ticker)}`}
                lead={<Monogram ticker={h.ticker} />}
                title={h.ticker}
                meta={[h.name, h.exchange].filter(Boolean).join(" · ")}
              />
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

function WatchlistCard() {
  const list = useWatchlist();
  const week = useGameWeeks().data?.[0]; // the game week containing today
  const earnings = useWeekEarnings(week);
  const live = useLivePrices(list.data?.map((w) => w.ticker) ?? []);
  const n = list.data?.length ?? 0;
  return (
    <Card
      label="Your watchlist"
      right={n > 0 ? <span className="meta">{live.size > 0 ? "Live · " : ""}{n} of {WATCHLIST_MAX}</span> : undefined}
    >
      {list.isPending ? (
        <SkeletonRows n={3} />
      ) : list.isError ? (
        <ErrorNote error={list.error} retry={() => list.refetch()} />
      ) : n === 0 ? (
        <Empty>Tap Watch on a stock's page to keep it here. Only you see your list.</Empty>
      ) : (
        <div className="list">
          {list.data.map((w) => (
            <WatchRow key={w.ticker} w={w} e={earnings.get(w.ticker)} t={live.get(w.ticker)} />
          ))}
        </div>
      )}
    </Card>
  );
}

/** One watched stock with today's price and change: its cached overview, moved by live
 * trades while the market trades. */
function WatchRow({ w, e, t }: { w: WatchItem; e: EarningsEvent | undefined; t: LiveTrade | undefined }) {
  const o = useOverview(w.ticker);
  const now = o.data ? livePrice(o.data, t) : null;
  return (
    <Row
      href={`/research/${encodeURIComponent(w.ticker)}`}
      lead={<Monogram ticker={w.ticker} />}
      title={<>{w.ticker}<EarningsBadge e={e} /></>}
      meta={o.data?.name ?? w.name ?? undefined}
      value={o.isPending ? <Skeleton h={14} w={56} /> : price(now?.price ?? null)}
      sub={now ? <Return v={now.change_pct} /> : undefined}
    />
  );
}

function RecentCard() {
  const recent = useRecent();
  const me = useMe();
  const people = useParticipants();
  const nameOf = (id: number) =>
    id === me.data?.id ? "You" : (people.data?.find((p) => p.id === id)?.display_name ?? "Someone");
  return (
    <Card label="Recently viewed">
      {recent.isPending ? (
        <SkeletonRows n={3} />
      ) : recent.isError ? (
        <ErrorNote error={recent.error} retry={() => recent.refetch()} />
      ) : recent.data.length === 0 ? (
        <Empty>Stocks any of you open show up here.</Empty>
      ) : (
        <div className="list">
          {recent.data.map((r) => (
            <Row
              key={r.ticker}
              href={`/research/${encodeURIComponent(r.ticker)}`}
              lead={<Monogram ticker={r.ticker} />}
              title={r.ticker}
              meta={`${r.name ? `${r.name} · ` : ""}${nameOf(r.viewed_by)}, ${when(r.viewed_at)}`}
            />
          ))}
        </div>
      )}
    </Card>
  );
}
