// /research: Desktop master-detail split-pane (persistent Search + Live Watchlist + Recent on left,
// overview or Stock Tearsheet on right; context/REDESIGN_PLAN.md §5F RD6).
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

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
import { Badge, Card, Empty, ErrorNote, Monogram, Return, Row, Skeleton, SkeletonRows } from "../../components/ui";
import { price, when } from "../../lib/format";
import { livePrice, stockHref, weekdayShort } from "../../lib/research";
import { ResearchFooter, useTickFlash } from "./parts";

export default function ResearchHome() {
  const watchlist = useWatchlist();
  const recent = useRecent();
  const quickTickers = [
    ...(watchlist.data ?? []).map((w) => w.ticker),
    ...(recent.data ?? []).map((r) => r.ticker),
  ].filter((t, i, arr) => arr.indexOf(t) === i).slice(0, 10);

  return (
    <>
      <div className="page-head">
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Finnhub desk · quotes, fundamentals & filings</span>
          <h1 className="page-title">Research</h1>
        </div>
      </div>

      <div className="research-split">
        <aside className="research-rail" aria-label="Stock search and watchlist">
          <ResearchRail />
        </aside>

        <section className="research-desk-empty">
          <Card flat label="Stock tearsheet">
            <div className="stack" style={{ gap: 14 }}>
              <h2 className="section-title">Select a stock to open its tearsheet</h2>
              <p className="meta" style={{ margin: 0 }}>
                Pick any company from your Watchlist, Recently Viewed, or search on the left — or press{" "}
                <kbd className="kbd">⌘K</kbd> from anywhere.
              </p>
              {quickTickers.length > 0 && (
                <div className="stack" style={{ gap: 6 }}>
                  <span className="micro">Quick open</span>
                  <div className="row-wrap" style={{ gap: 6 }}>
                    {quickTickers.map((t) => (
                      <Link key={t} to={stockHref(t)} className="btn chip">
                        {t}
                      </Link>
                    ))}
                  </div>
                </div>
              )}
              <div className="row-wrap" style={{ gap: 8, marginTop: 4 }}>
                <Link to="/research/market" className="btn small">US Market & News →</Link>
                <Link to="/research/calendar" className="btn small">Earnings & IPO Calendar →</Link>
              </div>
            </div>
          </Card>
        </section>
      </div>
      <ResearchFooter />
    </>
  );
}

/** Persistent left pane shared by /research and /research/:ticker on desktop (>= 1024px). */
export function ResearchRail({ activeTicker }: { activeTicker?: string }) {
  return (
    <div className="stack" style={{ gap: 16 }}>
      <SearchCard />
      <WatchlistCard activeTicker={activeTicker} />
      <RecentCard activeTicker={activeTicker} />
    </div>
  );
}

/** Phone horizontal scrollable watchlist chips at the top of Stock pages (< 1024px). */
export function PhoneWatchlistStrip({ activeTicker }: { activeTicker: string }) {
  const list = useWatchlist();
  if (!list.data || list.data.length === 0) return null;
  return (
    <nav className="watchlist-strip" aria-label="Your watchlist">
      {list.data.map((w) => (
        <Link
          key={w.ticker}
          to={stockHref(w.ticker)}
          className={`btn chip${w.ticker === activeTicker ? " active" : ""}`}
        >
          {w.ticker}
        </Link>
      ))}
    </nav>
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
    navigate(`/research/${encodeURIComponent(first && q === typed ? first.ticker : typed.toUpperCase())}`);
    setText("");
  };

  return (
    <Card label="Find a stock">
      <form onSubmit={submit} role="search">
        <label className="sr-only" htmlFor="research-q">Ticker or company name</label>
        <input
          id="research-q"
          className="input plain"
          placeholder="Ticker or company name…"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </form>
      {q && (
        <div style={{ marginTop: 8 }}>
          {hits.isPending ? (
            <SkeletonRows n={3} />
          ) : hits.isError ? (
            <ErrorNote error={hits.error} retry={() => hits.refetch()} />
          ) : hits.data.length === 0 ? (
            <Empty>No allowed stock matches “{q}”. Press Enter to look up {q.toUpperCase()} anyway.</Empty>
          ) : (
            <div className="list">
              {hits.data.slice(0, 8).map((h) => (
                <Row
                  key={h.ticker}
                  href={`/research/${encodeURIComponent(h.ticker)}`}
                  lead={<Monogram ticker={h.ticker} />}
                  title={<span className="mono strong">{h.ticker}</span>}
                  meta={[h.name, h.exchange].filter(Boolean).join(" · ")}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

function WatchlistCard({ activeTicker }: { activeTicker?: string }) {
  const list = useWatchlist();
  const week = useGameWeeks().data?.[0];
  const earnings = useWeekEarnings(week);
  const live = useLivePrices(list.data?.map((w) => w.ticker) ?? []);
  const n = list.data?.length ?? 0;

  return (
    <Card
      label="Your watchlist"
      right={
        n > 0 ? (
          <span className="meta mono">
            {live.size > 0 ? "LIVE · " : ""}
            {n}/{WATCHLIST_MAX}
          </span>
        ) : undefined
      }
    >
      {list.isPending ? (
        <SkeletonRows n={3} />
      ) : list.isError ? (
        <ErrorNote error={list.error} retry={() => list.refetch()} />
      ) : n === 0 ? (
        <Empty>Tap Watch on a stock's tearsheet to keep it here.</Empty>
      ) : (
        <div className="list">
          {list.data.map((w) => (
            <WatchRow
              key={w.ticker}
              w={w}
              e={earnings.get(w.ticker)}
              t={live.get(w.ticker)}
              active={w.ticker === activeTicker}
            />
          ))}
        </div>
      )}
    </Card>
  );
}

function WatchRow({
  w,
  e,
  t,
  active,
}: {
  w: WatchItem;
  e: EarningsEvent | undefined;
  t: LiveTrade | undefined;
  active: boolean;
}) {
  const o = useOverview(w.ticker);
  const now = o.data ? livePrice(o.data, t) : null;
  const flash = useTickFlash(now?.price, Boolean(now?.live));

  return (
    <Link
      to={stockHref(w.ticker)}
      className={`lrow compact-row archive-row${active ? " selected" : ""}`}
    >
      <div className="lrow-body">
        <span className="lrow-title">
          <span className="mono strong">{w.ticker}</span>
          {e && <Badge kind="urgent">ERN {weekdayShort(e.date)}</Badge>}
        </span>
        {(o.data?.name ?? w.name) && (
          <span className="meta" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {o.data?.name ?? w.name}
          </span>
        )}
      </div>
      <div className="lrow-value">
        {o.isPending ? (
          <Skeleton h={14} w={52} />
        ) : (
          <span key={flash.seq} className={`mono strong${flash.dir ? ` tick-${flash.dir}` : ""}`}>
            {price(now?.price ?? null)}
          </span>
        )}
        {now && <span className="meta"><Return v={now.change_pct} /></span>}
      </div>
    </Link>
  );
}

function RecentCard({ activeTicker }: { activeTicker?: string }) {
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
          {recent.data.slice(0, 8).map((r) => (
            <Link
              key={r.ticker}
              to={stockHref(r.ticker)}
              className={`lrow compact-row archive-row${r.ticker === activeTicker ? " selected" : ""}`}
            >
              <Monogram ticker={r.ticker} />
              <div className="lrow-body">
                <span className="lrow-title mono strong">{r.ticker}</span>
                <span className="meta">
                  {r.name ? `${r.name} · ` : ""}
                  {nameOf(r.viewed_by)}, {when(r.viewed_at)}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </Card>
  );
}
