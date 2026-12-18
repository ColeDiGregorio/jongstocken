// /research/:ticker: Broadsheet Stock Tearsheet inside the Research master-detail split-pane
// (context/REDESIGN_PLAN.md §5F RD6). Each section loads on its own.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";

import { ApiError, api } from "../../api/client";
import { useCurrentWeek, useMe, useRunningWeek } from "../../api/hooks";
import {
  useAnalysts,
  useFilings,
  useFinancials,
  useInsiderSentiment,
  useInsiders,
  useLivePrices,
  useNews,
  useOverview,
  usePeers,
  useRecordView,
  useStats,
  useWatchlist,
  useWatchToggle,
  type FiscalYear,
  type Overview,
} from "../../api/research";
import type { Pick } from "../../api/types";
import { ColumnBars, EpsBars, PairedEpsBars, RangeBar, RecBars } from "../../components/charts/ResearchCharts";
import {
  Badge,
  Card,
  CountUp,
  Empty,
  ErrorNote,
  Monogram,
  Return,
  Row,
  Skeleton,
  SkeletonRows,
  Tabs,
  useToast,
} from "../../components/ui";
import {
  bigMoney,
  compact,
  dateLong,
  day,
  errorMessage,
  fixed,
  money,
  pct,
  plainPct,
  price,
  signedInt,
  when,
} from "../../lib/format";
import {
  earningsHour,
  growth,
  inWeek,
  livePrice,
  margin,
  safeUrl,
  sentimentSummary,
  siteLabel,
  stockHref,
  weekdayShort,
} from "../../lib/research";
import { PhoneWatchlistStrip, ResearchRail } from "./ResearchHome";
import { Ext, Fresh, linkable, NewsRow, ResearchFooter, ShowMore, useTickFlash } from "./parts";

export default function Stock() {
  const ticker = decodeURIComponent(useParams().ticker ?? "").toUpperCase();
  return (
    <>
      <PhoneWatchlistStrip activeTicker={ticker} />
      <div className="research-split">
        <aside className="research-rail research-rail-desktop" aria-label="Stock search and watchlist">
          <ResearchRail activeTicker={ticker} />
        </aside>
        <div className="research-tearsheet">
          {/* keyed by ticker: moving to a peer starts every section fresh */}
          <StockBody key={ticker} ticker={ticker} />
        </div>
      </div>
      <ResearchFooter />
    </>
  );
}

type ChartTab = "eps" | "revenue" | "insiders";

function StockBody({ ticker }: { ticker: string }) {
  const found = useOverview(ticker).isSuccess;
  return (
    <div className="stack" style={{ gap: 20 }}>
      <Header ticker={ticker} />
      {found && (
        <>
          {/* Row 1: 52W Range + Key Stats | Wall St Consensus + Next Earnings */}
          <div className="grid halves">
            <RangeAndStatsCard ticker={ticker} />
            <ConsensusCard ticker={ticker} />
          </div>

          {/* Row 2: Tabbed Fundamental Charts (Quarterly EPS | Annual Revenue | Insider Sentiment) */}
          <FundamentalsChartsCard ticker={ticker} />

          {/* Row 3: News, Similar Companies chips, Latest Insider Trades & SEC Filings */}
          <div className="grid split">
            <NewsCard ticker={ticker} />
            <PeersCard ticker={ticker} />
          </div>
          <div className="grid halves">
            <InsidersTradesCard ticker={ticker} />
            <FilingsCard ticker={ticker} />
          </div>
        </>
      )}
    </div>
  );
}

// ---------- editorial tearsheet header + 1-click Pick CTA ----------

function Logo({ o }: { o: Overview }) {
  const [broken, setBroken] = useState(false);
  const src = safeUrl(o.logo);
  if (!src || broken) return <Monogram ticker={o.ticker} />;
  return <img className="logo" src={src} alt="" onError={() => setBroken(true)} />;
}

function Header({ ticker }: { ticker: string }) {
  const q = useOverview(ticker);
  const stats = useStats(ticker);
  const analysts = useAnalysts(ticker);
  const open = useCurrentWeek();
  const running = useRunningWeek();
  const live = useLivePrices(q.data ? [q.data.ticker] : []);
  const record = useRecordView();
  const seen = q.data?.ticker;
  const { mutate } = record;

  useEffect(() => {
    if (seen) mutate(seen);
  }, [seen, mutate]);

  const now = q.data ? livePrice(q.data, live.get(q.data.ticker)) : null;
  const flash = useTickFlash(now?.price, Boolean(now?.live));

  if (q.isPending)
    return (
      <Card hero>
        <div className="stack" style={{ gap: 10 }}>
          <Skeleton h={22} w="40%" />
          <Skeleton h={32} w="25%" />
          <Skeleton h={12} w="55%" />
        </div>
      </Card>
    );
  if (q.isError)
    return (
      <Card hero>
        <h1 className="page-title" style={{ marginBottom: 8 }}>{ticker}</h1>
        <ErrorNote error={q.error} retry={() => q.refetch()} />
      </Card>
    );

  const o = q.data;
  const site = safeUrl(o.website);
  const nextEarn = analysts.data?.next_earnings ?? null;
  const runningWeek = running.data?.ended ? null : running.data?.week;
  const earnSoon =
    nextEarn && (inWeek(nextEarn.date, runningWeek) || inWeek(nextEarn.date, open.data)) ? nextEarn : null;

  return (
    <Card hero right={o.freshness.stale ? <Fresh f={o.freshness} /> : undefined}>
      <div className="stack" style={{ gap: 14 }}>
        {/* Top meta strip: ALLOWED, exchange, market cap, P/E, EARNINGS urgent tag */}
        <div className="row-wrap" style={{ gap: 8 }}>
          {o.allowed ? <Badge kind="good">Allowed</Badge> : <Badge kind="neutral">Not allowed</Badge>}
          {earnSoon && (
            <Badge kind="urgent">
              Earnings {weekdayShort(earnSoon.date)}
            </Badge>
          )}
          {o.exchange && <span className="meta mono">{o.exchange}</span>}
          {o.market_cap && <span className="meta mono">Cap {bigMoney(o.market_cap)}</span>}
          {stats.data?.pe_ttm && <span className="meta mono">P/E {fixed(stats.data.pe_ttm)}</span>}
          {site && <Ext href={site} className="meta text-link">{siteLabel(site)}</Ext>}
        </div>

        {/* Title + Actions (Watch + Pick [TICKER]) */}
        <div className="tearsheet-head">
          <div className="stock-head" style={{ minWidth: 0 }}>
            <Logo o={o} />
            <div className="stack" style={{ gap: 2, minWidth: 0 }}>
              <h1 className="page-title">{o.name ?? o.ticker}</h1>
              <span className="meta">
                <span className="mono strong" style={{ color: "var(--text)" }}>{o.ticker}</span>
                {o.industry ? ` · ${o.industry}` : ""}
              </span>
            </div>
          </div>

          <div className="tearsheet-actions">
            <WatchButton ticker={o.ticker} />
            {o.allowed && <PickStockButton ticker={o.ticker} />}
          </div>
        </div>

        {/* Live Price + 700ms directional tick flash */}
        <div className="stack" style={{ gap: 6 }}>
          <div className="row-wrap" style={{ gap: 12, alignItems: "baseline" }}>
            <span
              key={flash.seq}
              className={`hero-num${flash.dir ? ` tick-${flash.dir}` : ""}`}
            >
              <CountUp value={now?.price ?? null} format={price} />
            </span>
            <Return v={now?.change_pct ?? null} strong animate />
            <span className="meta mono">{money(now?.change ?? null, true)} today</span>
            {now?.live && <Badge kind="info" pulse>Live</Badge>}
          </div>
          <span className="meta mono">
            Open {price(o.open)} · High {price(o.high)} · Low {price(o.low)} · Prev {price(o.previous_close)}
            {now?.at ? ` · ${now.live ? "Trade" : "Quote"} ${when(now.at)} ET` : ""}
          </span>
        </div>
      </div>
    </Card>
  );
}

/** ★ Watching secondary keycap. */
function WatchButton({ ticker }: { ticker: string }) {
  const list = useWatchlist();
  const toggle = useWatchToggle(ticker);
  const toast = useToast();
  if (!list.data) return null;
  const watching = list.data.some((w) => w.ticker === ticker);
  return (
    <button
      type="button"
      className="btn small"
      aria-pressed={watching}
      disabled={toggle.isPending}
      onClick={() =>
        toggle.mutate(!watching, {
          onSuccess: () => toast(watching ? `Removed ${ticker} from watchlist` : `Watching ${ticker}`),
          onError: (e) => toast(errorMessage((e as { code?: string }).code)),
        })
      }
    >
      {watching ? "★ Watching" : "☆ Watch"}
    </button>
  );
}

/** 1-click "Pick [TICKER]" primary Claret keycap for the open week. */
function PickStockButton({ ticker }: { ticker: string }) {
  const current = useCurrentWeek();
  const me = useMe();
  const toast = useToast();
  const qc = useQueryClient();

  const open = current.data?.accepting_picks ? current.data : null;
  const save = useMutation({
    mutationFn: () =>
      api<Pick>(`/weeks/${open!.id}/picks/${me.data!.id}`, {
        method: "PUT",
        body: JSON.stringify({ ticker }),
      }),
    onSuccess: (pick) => {
      toast(`Pick saved: ${pick.ticker} for Week ${open!.id}`);
      qc.invalidateQueries({ queryKey: ["weeks"] });
    },
    onError: (err) => {
      toast(errorMessage(err instanceof ApiError ? err.code : undefined));
      if (err instanceof ApiError && err.code === "pick_locked") qc.invalidateQueries({ queryKey: ["weeks"] });
    },
  });

  if (!open || !me.data) return null;
  const mine = open.picks.find((p) => p.participant.id === me.data.id);
  const taken = open.picks.find((p) => p.participant.id !== me.data.id && p.ticker === ticker);

  if (mine?.ticker === ticker) {
    return (
      <button type="button" className="btn small" disabled>
        ✓ Your Wk {open.id} pick
      </button>
    );
  }
  if (taken) {
    return (
      <button type="button" className="btn small" disabled title={`${taken.participant.display_name} already picked ${ticker}`}>
        Picked by {taken.participant.display_name}
      </button>
    );
  }

  return (
    <button
      type="button"
      className="btn primary small"
      disabled={save.isPending}
      onClick={() => save.mutate()}
    >
      {save.isPending ? "Saving…" : `Pick ${ticker}`}
    </button>
  );
}

// ---------- Row 1: 52-Week Range + Key Stats | Wall St Consensus ----------

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="kv">
      <span className="micro">{label}</span>
      <span className="mono strong">{children}</span>
    </div>
  );
}

function RangeAndStatsCard({ ticker }: { ticker: string }) {
  const q = useStats(ticker);
  const o = useOverview(ticker);
  if (q.isPending) return <Card flat label="52-week range & stats"><Skeleton h={140} /></Card>;
  if (q.isError) return <Card flat label="52-week range & stats"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const s = q.data;
  return (
    <Card flat label="52-week range & stats" right={<Fresh f={s.freshness} />}>
      <div className="stack" style={{ gap: 20 }}>
        <RangeBar low={s.week52_low} high={s.week52_high} current={o.data?.price ?? null} />
        <div className="kv-grid">
          <Stat label="5 days"><Return v={s.return_5d} /></Stat>
          <Stat label="13 weeks"><Return v={s.return_13w} /></Stat>
          <Stat label="52 weeks"><Return v={s.return_52w} /></Stat>
          <Stat label="YTD"><Return v={s.return_ytd} /></Stat>
          <Stat label="P/E">{fixed(s.pe_ttm)}</Stat>
          <Stat label="Fwd P/E">{fixed(s.forward_pe)}</Stat>
          <Stat label="EPS (TTM)">{s.eps_ttm === null ? "—" : `$${fixed(s.eps_ttm)}`}</Stat>
          <Stat label="Net margin">{plainPct(s.net_margin)}</Stat>
          <Stat label="Rev growth"><Return v={s.revenue_growth} /></Stat>
          <Stat label="Beta">{fixed(s.beta)}</Stat>
          <Stat label="Div yield">{plainPct(s.dividend_yield)}</Stat>
          <Stat label="Avg vol (10d)">{compact(s.avg_volume_10d)}</Stat>
        </div>
      </div>
    </Card>
  );
}

function ConsensusCard({ ticker }: { ticker: string }) {
  const q = useAnalysts(ticker);
  const open = useCurrentWeek();
  const running = useRunningWeek();
  if (q.isPending) return <Card flat label="Wall St consensus"><SkeletonRows n={4} /></Card>;
  if (q.isError) return <Card flat label="Wall St consensus"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const a = q.data;
  const next = a.next_earnings;
  const runningWeek = running.data?.ended ? null : running.data?.week;
  const flag = next
    ? inWeek(next.date, runningWeek)
      ? "During running week"
      : inWeek(next.date, open.data)
        ? "In open week"
        : null
    : null;

  return (
    <Card flat label="Wall St consensus" right={<Fresh f={a.freshness} />}>
      <div className="stack" style={{ gap: 18 }}>
        {a.recommendations.length ? <RecBars months={a.recommendations} /> : <Empty>No analyst ratings.</Empty>}
        <div className="stack" style={{ gap: 6, paddingTop: 12, borderTop: "1px solid var(--rule)" }}>
          <span className="micro">Next earnings</span>
          {next ? (
            <>
              <span className="strong">
                {day(next.date)}
                {earningsHour(next.hour) ? `, ${earningsHour(next.hour)}` : ""}
              </span>
              <div className="row-wrap">
                {flag && <Badge kind="urgent">{flag}</Badge>}
                {next.eps_estimate && <span className="meta mono">EPS est. ${fixed(next.eps_estimate)}</span>}
              </div>
            </>
          ) : (
            <span className="meta">No date announced in the next four months.</span>
          )}
        </div>
      </div>
    </Card>
  );
}

// ---------- Row 2: Tabbed Fundamental Charts (Quarterly EPS | Annual Revenue | Insider Sentiment) ----------

const fyShort = (y: FiscalYear) => `FY${String(y.year).slice(2)}`;
const monthShort = (m: string) =>
  new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" }).format(new Date(`${m}T00:00:00Z`));
const monthYear = (m: string) =>
  new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(`${m}T00:00:00Z`));

function FundamentalsChartsCard({ ticker }: { ticker: string }) {
  const [tab, setTab] = useState<ChartTab>("eps");
  return (
    <Card
      label="Fundamentals & sentiment"
      right={
        <Tabs
          segmented
          label="Fundamental chart"
          value={tab}
          onChange={setTab}
          options={[
            { value: "eps", label: "Quarterly EPS" },
            { value: "revenue", label: "Annual Revenue" },
            { value: "insiders", label: "Insider Sentiment" },
          ]}
        />
      }
    >
      {tab === "eps" ? (
        <EpsPanel ticker={ticker} />
      ) : tab === "revenue" ? (
        <RevenuePanel ticker={ticker} />
      ) : (
        <InsiderSentimentPanel ticker={ticker} />
      )}
    </Card>
  );
}

function EpsPanel({ ticker }: { ticker: string }) {
  const analysts = useAnalysts(ticker);
  const stats = useStats(ticker);
  if (analysts.isPending) return <Skeleton h={120} />;
  if (analysts.isError) return <ErrorNote error={analysts.error} retry={() => analysts.refetch()} />;
  if (analysts.data.earnings.length > 0) {
    return <PairedEpsBars earnings={analysts.data.earnings} />;
  }
  if (stats.data && stats.data.eps_quarterly.length >= 2) {
    return <EpsBars points={stats.data.eps_quarterly} />;
  }
  return <Empty>No quarterly EPS history available.</Empty>;
}

function RevenuePanel({ ticker }: { ticker: string }) {
  const q = useFinancials(ticker);
  const [picked, setPicked] = useState<number | null>(null);
  if (q.isPending) return <Skeleton h={140} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  const years = q.data.years;
  if (years.length === 0) return <Empty>Finnhub has no annual reports in US dollars for this stock.</Empty>;

  const i = Math.max(0, years.findIndex((y) => y.year === picked));
  const y = years[i]!;
  const prev = years[i + 1];
  const withRev = years.filter((r) => r.revenue !== null).reverse(); // oldest first

  return (
    <div className="stack" style={{ gap: 20 }}>
      {withRev.length > 1 && (
        <ColumnBars
          label="Annual revenue with YoY growth"
          positiveColor="var(--gain)"
          columns={withRev.map((r, idx) => {
            const prior = idx > 0 ? withRev[idx - 1]!.revenue : null;
            const yoy = growth(r.revenue, prior);
            return {
              key: String(r.year),
              label: fyShort(r),
              value: Number(r.revenue),
              text: bigMoney(r.revenue),
              topText: yoy !== null ? pct(yoy) : null,
            };
          })}
        />
      )}

      {years.length > 1 && (
        <Tabs
          label="Fiscal year"
          value={String(y.year)}
          onChange={(v) => setPicked(Number(v))}
          options={years.map((r) => ({ value: String(r.year), label: fyShort(r) }))}
        />
      )}

      <div className="kv-grid">
        <Stat label="Revenue">{bigMoney(y.revenue)}</Stat>
        <Stat label="Revenue YoY"><Return v={growth(y.revenue, prev?.revenue ?? null)} /></Stat>
        <Stat label="Net income">{bigMoney(y.net_income)}</Stat>
        <Stat label="Gross margin">{plainPct(margin(y.gross_profit, y))}</Stat>
        <Stat label="Operating margin">{plainPct(margin(y.operating_income, y))}</Stat>
        <Stat label="Net margin">{plainPct(margin(y.net_income, y))}</Stat>
        <Stat label="EPS (diluted)">{y.eps_diluted === null ? "—" : `$${fixed(y.eps_diluted)}`}</Stat>
        <Stat label="Operating cash flow">{bigMoney(y.operating_cash_flow)}</Stat>
        <Stat label="Free cash flow">{bigMoney(y.free_cash_flow)}</Stat>
      </div>

      <span className="meta">
        Fiscal year ended {dateLong(y.end_date)}, from the {y.form}
        {y.filed ? ` filed ${dateLong(y.filed)}` : ""}. As filed (EPS not split-adjusted).
      </span>
    </div>
  );
}

function InsiderSentimentPanel({ ticker }: { ticker: string }) {
  const q = useInsiderSentiment(ticker);
  if (q.isPending) return <Skeleton h={96} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  const months = q.data.months;
  if (months.length === 0) return <Empty>No insider buying or selling in the last 12 months.</Empty>;
  const s = sentimentSummary(months);
  return (
    <div className="stack" style={{ gap: 10 }}>
      <ColumnBars
        label="Insider MSPR sentiment by month from −100 (selling) to +100 (buying)"
        values={false}
        domain={[-100, 100]}
        positiveColor="var(--gain)"
        columns={months.map((m) => ({
          key: m.month,
          label: monthShort(m.month),
          value: Number(m.mspr),
          text: `${monthYear(m.month)} MSPR ${fixed(m.mspr, 0)}, net ${signedInt(m.change)} shares`,
        }))}
      />
      <span className="meta">
        {s.net === 0 ? "No net change" : `Net ${s.net > 0 ? "bought" : "sold"} ${compact(Math.abs(s.net))} shares`} over
        12 months ({s.buying} {s.buying === 1 ? "month" : "months"} buying, {s.selling} selling). MSPR runs −100 to +100.
      </span>
    </div>
  );
}

// ---------- Row 3: News, Similar Companies chips, Latest Insider Trades & SEC Filings ----------

function NewsCard({ ticker }: { ticker: string }) {
  const q = useNews(ticker);
  if (q.isPending) return <Card flat label="News this week"><SkeletonRows n={5} /></Card>;
  if (q.isError) return <Card flat label="News this week"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const items = linkable(q.data.items);
  return (
    <Card flat label="News this week" right={<Fresh f={q.data.freshness} />}>
      {items.length === 0 ? (
        <Empty>No news in the last 7 days.</Empty>
      ) : (
        <ShowMore items={items} n={6}>
          {(n) => <NewsRow key={n.url} n={n} />}
        </ShowMore>
      )}
    </Card>
  );
}

function PeersCard({ ticker }: { ticker: string }) {
  const q = usePeers(ticker);
  if (q.isPending) return <Card flat label="Similar companies"><SkeletonRows n={3} /></Card>;
  if (q.isError) return <Card flat label="Similar companies"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  return (
    <Card flat label="Similar companies" right={<Fresh f={q.data.freshness} />}>
      {q.data.peers.length === 0 ? (
        <Empty>Finnhub lists no similar companies.</Empty>
      ) : (
        <div className="row-wrap" style={{ gap: 6 }}>
          {q.data.peers.slice(0, 14).map((p) => (
            <Link
              key={p.ticker}
              to={stockHref(p.ticker)}
              className="btn chip"
              title={p.name ?? p.ticker}
            >
              {p.ticker}
            </Link>
          ))}
        </div>
      )}
    </Card>
  );
}

function InsidersTradesCard({ ticker }: { ticker: string }) {
  const q = useInsiders(ticker);
  return (
    <Card flat label="Latest insider trades" right={q.data ? <Fresh f={q.data.freshness} /> : undefined}>
      {q.isPending ? (
        <SkeletonRows n={4} />
      ) : q.isError ? (
        <ErrorNote error={q.error} retry={() => q.refetch()} />
      ) : q.data.trades.length === 0 ? (
        <Empty>No insider trades reported lately.</Empty>
      ) : (
        <ShowMore items={q.data.trades} n={5}>
          {(t) => (
            <Row
              key={`${t.name}-${t.transaction_date}-${t.shares}-${t.price}`}
              lead={<span className={`monogram ${t.kind === "buy" ? "gain" : t.kind === "sell" ? "loss" : ""}`}>{t.code || "?"}</span>}
              title={t.name}
              meta={`${t.kind[0]!.toUpperCase()}${t.kind.slice(1)}${t.transaction_date ? ` · ${dateLong(t.transaction_date)}` : ""}`}
              value={`${signedInt(t.shares)} sh`}
              sub={t.price ? `at ${price(t.price)}` : undefined}
            />
          )}
        </ShowMore>
      )}
    </Card>
  );
}

function FilingsCard({ ticker }: { ticker: string }) {
  const q = useFilings(ticker);
  if (q.isPending) return <Card flat label="SEC filings"><SkeletonRows n={4} /></Card>;
  if (q.isError) return <Card flat label="SEC filings"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  return (
    <Card flat label="SEC filings" right={<Fresh f={q.data.freshness} />}>
      {q.data.filings.length === 0 ? (
        <Empty>No recent filings.</Empty>
      ) : (
        <ShowMore items={q.data.filings} n={5}>
          {(f) => {
            const url = safeUrl(f.url);
            const body = (
              <>
                <span className="monogram">{f.form.slice(0, 4)}</span>
                <div className="lrow-body">
                  <span className="lrow-title">Form {f.form}</span>
                  <span className="meta">{f.filed ? `Filed ${dateLong(f.filed)}` : "Filing date unknown"}</span>
                </div>
              </>
            );
            const key = `${f.form}-${f.filed}-${f.url}`;
            return url ? <Ext key={key} href={url} className="lrow">{body}</Ext> : <div key={key} className="lrow">{body}</div>;
          }}
        </ShowMore>
      )}
    </Card>
  );
}
