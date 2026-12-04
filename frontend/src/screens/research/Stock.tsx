// /research/:ticker: one stock's page. Each card loads on its own, so a slow or failing
// section only blanks itself (context/RESEARCH_PLAN.md, phase R2).
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";

import { useCurrentWeek, useRunningWeek } from "../../api/hooks";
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
import { ColumnBars, EpsBars, RangeBar, RecBars } from "../../components/charts/ResearchCharts";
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
  quarterLabel,
  safeUrl,
  sentimentSummary,
  siteLabel,
} from "../../lib/research";
import { Ext, Fresh, linkable, NewsRow, ResearchFooter, ShowMore } from "./parts";

export default function Stock() {
  const ticker = decodeURIComponent(useParams().ticker ?? "").toUpperCase();
  return (
    <>
      <div className="page-head">
        <Link to="/research" className="meta">← Research</Link>
      </div>
      {/* keyed by ticker: moving to a peer starts every card (and "Show all") fresh */}
      <StockBody key={ticker} ticker={ticker} />
      <ResearchFooter />
    </>
  );
}

function StockBody({ ticker }: { ticker: string }) {
  // The sections load once Finnhub knows the stock, so a typo costs one call, not eight.
  const found = useOverview(ticker).isSuccess;
  return (
    <div className="grid">
      <Header ticker={ticker} />
      {found && (
        <>
        <div className="grid split">
          <StatsCard ticker={ticker} />
          <AnalystsCard ticker={ticker} />
        </div>
        <FinancialsCard ticker={ticker} />
        <div className="grid split">
          <NewsCard ticker={ticker} />
          <PeersCard ticker={ticker} />
        </div>
        <div className="grid halves">
          <InsidersCard ticker={ticker} />
          <FilingsCard ticker={ticker} />
        </div>
        </>
      )}
    </div>
  );
}

// ---------- header (hero) ----------

function Logo({ o }: { o: Overview }) {
  const [broken, setBroken] = useState(false);
  const src = safeUrl(o.logo);
  if (!src || broken) return <Monogram ticker={o.ticker} />;
  return <img className="logo" src={src} alt="" onError={() => setBroken(true)} />;
}

function Header({ ticker }: { ticker: string }) {
  const q = useOverview(ticker);
  const live = useLivePrices(q.data ? [q.data.ticker] : []);
  const record = useRecordView();
  const seen = q.data?.ticker;
  const { mutate } = record;
  useEffect(() => {
    if (seen) mutate(seen); // only stocks Finnhub knows go in the shared recent list
  }, [seen, mutate]);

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
      <Card>
        <h1 className="page-title" style={{ marginBottom: 8 }}>{ticker}</h1>
        <ErrorNote error={q.error} retry={() => q.refetch()} />
      </Card>
    );
  const o = q.data;
  const now = livePrice(o, live.get(o.ticker));
  const site = safeUrl(o.website);
  return (
    <Card hero right={o.freshness.stale ? <Fresh f={o.freshness} /> : undefined}>
      <div className="stock-head">
        <Logo o={o} />
        <div className="stack" style={{ gap: 2, minWidth: 0 }}>
          <h1 className="page-title" style={{ margin: 0 }}>{o.name ?? o.ticker}</h1>
          <span className="meta">{[o.ticker, o.exchange, o.industry].filter(Boolean).join(" · ")}</span>
        </div>
        <WatchButton ticker={o.ticker} />
      </div>
      <div className="stack" style={{ gap: 8, marginTop: 16 }}>
        <div className="row-wrap" style={{ gap: 12 }}>
          <span className="hero-num"><CountUp value={now.price} format={price} /></span>
          <Return v={now.change_pct} strong animate />
          <span className="meta">{money(now.change, true)} today</span>
          {now.live && <Badge kind="info" pulse>Live</Badge>}
        </div>
        <div className="row-wrap">
          {o.allowed ? <Badge kind="good">Allowed in the game</Badge> : <Badge kind="neutral">Not allowed in the game</Badge>}
          {o.market_cap && <span className="meta">Market cap {bigMoney(o.market_cap)}</span>}
          {site && (
            <Ext href={site} className="meta">{siteLabel(site)}</Ext>
          )}
        </div>
        <span className="meta">
          Open {price(o.open)} · High {price(o.high)} · Low {price(o.low)} · Prev close {price(o.previous_close)}
          {now.at ? ` · ${now.live ? "Last trade" : "Quote"} ${when(now.at)} ET` : ""}
        </span>
      </div>
    </Card>
  );
}

/** Watch / Watching: adds the stock to your own watchlist on /research (R5). */
function WatchButton({ ticker }: { ticker: string }) {
  const list = useWatchlist();
  const toggle = useWatchToggle(ticker);
  const toast = useToast();
  if (!list.data) return null;
  const watching = list.data.some((w) => w.ticker === ticker);
  return (
    <button
      type="button"
      className={`btn small${watching ? "" : " primary"}`}
      style={{ marginLeft: "auto", flex: "none" }}
      aria-pressed={watching}
      disabled={toggle.isPending}
      onClick={() =>
        toggle.mutate(!watching, {
          onSuccess: () => toast(watching ? `Removed ${ticker} from your watchlist` : `Watching ${ticker}`),
          onError: (e) => toast(errorMessage((e as { code?: string }).code)),
        })
      }
    >
      {watching ? "Watching" : "Watch"}
    </button>
  );
}

// ---------- stats ----------

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="kv">
      <span className="micro">{label}</span>
      <span className="strong">{children}</span>
    </div>
  );
}

function StatsCard({ ticker }: { ticker: string }) {
  const q = useStats(ticker);
  const o = useOverview(ticker);
  if (q.isPending) return <Card label="Key stats"><Skeleton h={120} /></Card>;
  if (q.isError) return <Card label="Key stats"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const s = q.data;
  return (
    <Card label="Key stats" right={<Fresh f={s.freshness} />}>
      <div className="stack" style={{ gap: 20 }}>
        <div className="stack" style={{ gap: 8 }}>
          <span className="micro">52-week range</span>
          <RangeBar low={s.week52_low} high={s.week52_high} current={o.data?.price ?? null} />
        </div>
        <div className="kv-grid">
          <Stat label="5 days"><Return v={s.return_5d} /></Stat>
          <Stat label="13 weeks"><Return v={s.return_13w} /></Stat>
          <Stat label="26 weeks"><Return v={s.return_26w} /></Stat>
          <Stat label="52 weeks"><Return v={s.return_52w} /></Stat>
          <Stat label="This year"><Return v={s.return_ytd} /></Stat>
          <Stat label="Beta">{fixed(s.beta)}</Stat>
          <Stat label="P/E">{fixed(s.pe_ttm)}</Stat>
          <Stat label="Forward P/E">{fixed(s.forward_pe)}</Stat>
          <Stat label="EPS (TTM)">{s.eps_ttm === null ? "—" : `$${fixed(s.eps_ttm)}`}</Stat>
          <Stat label="Dividend yield">{plainPct(s.dividend_yield)}</Stat>
          <Stat label="Net margin">{plainPct(s.net_margin)}</Stat>
          <Stat label="Revenue growth"><Return v={s.revenue_growth} /></Stat>
          <Stat label="Market cap">{bigMoney(s.market_cap)}</Stat>
          <Stat label="Avg volume (10d)">{compact(s.avg_volume_10d)}</Stat>
        </div>
        <div className="stack" style={{ gap: 8 }}>
          <span className="micro">Earnings per share, by quarter</span>
          <EpsBars points={s.eps_quarterly} />
        </div>
      </div>
    </Card>
  );
}

// ---------- financials (annual reports) ----------

const fyShort = (y: FiscalYear) => `FY${String(y.year).slice(2)}`;

function FinancialsCard({ ticker }: { ticker: string }) {
  const q = useFinancials(ticker);
  const [picked, setPicked] = useState<number | null>(null);
  if (q.isPending) return <Card label="Financials"><Skeleton h={120} /></Card>;
  if (q.isError) return <Card label="Financials"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const years = q.data.years;
  if (years.length === 0)
    return (
      <Card label="Financials" right={<Fresh f={q.data.freshness} />}>
        <Empty>Finnhub has no annual reports in US dollars for this stock.</Empty>
      </Card>
    );
  const i = Math.max(0, years.findIndex((y) => y.year === picked));
  const y = years[i]!;
  const prev = years[i + 1];
  const withRevenue = years.filter((r) => r.revenue !== null).reverse(); // oldest first
  return (
    <Card label="Financials" right={<Fresh f={q.data.freshness} />}>
      <div className="stack" style={{ gap: 20 }}>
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
          <Stat label="Revenue growth"><Return v={growth(y.revenue, prev?.revenue ?? null)} /></Stat>
          <Stat label="Net income">{bigMoney(y.net_income)}</Stat>
          <Stat label="Net income growth"><Return v={growth(y.net_income, prev?.net_income ?? null)} /></Stat>
          <Stat label="Gross margin">{plainPct(margin(y.gross_profit, y))}</Stat>
          <Stat label="Operating margin">{plainPct(margin(y.operating_income, y))}</Stat>
          <Stat label="Net margin">{plainPct(margin(y.net_income, y))}</Stat>
          <Stat label="EPS (diluted)">{y.eps_diluted === null ? "—" : `$${fixed(y.eps_diluted)}`}</Stat>
          <Stat label="Operating cash flow">{bigMoney(y.operating_cash_flow)}</Stat>
          <Stat label="Capital spending">{bigMoney(y.capex)}</Stat>
          <Stat label="Free cash flow">{bigMoney(y.free_cash_flow)}</Stat>
        </div>
        {withRevenue.length > 1 && (
          <div className="stack" style={{ gap: 8 }}>
            <span className="micro">Revenue by fiscal year</span>
            <ColumnBars
              label="Revenue by fiscal year"
              columns={withRevenue.map((r) => ({ key: String(r.year), label: fyShort(r), value: Number(r.revenue), text: bigMoney(r.revenue) }))}
            />
          </div>
        )}
        <span className="meta">
          Fiscal year ended {dateLong(y.end_date)}, from the {y.form}
          {y.filed ? ` filed ${dateLong(y.filed)}` : ""}. Numbers are as filed: EPS isn't adjusted for later
          stock splits.
        </span>
      </div>
    </Card>
  );
}

// ---------- analysts + earnings ----------

function AnalystsCard({ ticker }: { ticker: string }) {
  const q = useAnalysts(ticker);
  const open = useCurrentWeek();
  const running = useRunningWeek();
  if (q.isPending) return <Card label="Analysts & earnings"><SkeletonRows n={4} /></Card>;
  if (q.isError) return <Card label="Analysts & earnings"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const a = q.data;
  const next = a.next_earnings;
  const runningWeek = running.data?.ended ? null : running.data?.week;
  const flag = next
    ? inWeek(next.date, runningWeek)
      ? "During the running week"
      : inWeek(next.date, open.data)
        ? "In the week you're picking for"
        : null
    : null;
  return (
    <Card label="Analysts & earnings" right={<Fresh f={a.freshness} />}>
      <div className="stack" style={{ gap: 20 }}>
        <div className="stack" style={{ gap: 6 }}>
          <span className="micro">Next earnings</span>
          {next ? (
            <>
              <span className="strong">
                {day(next.date)}
                {earningsHour(next.hour) ? `, ${earningsHour(next.hour)}` : ""}
              </span>
              <div className="row-wrap">
                {flag && <Badge kind="warn">{flag}</Badge>}
                {next.eps_estimate && <span className="meta">EPS estimate ${fixed(next.eps_estimate)}</span>}
              </div>
            </>
          ) : (
            <span className="meta">No date announced in the next four months.</span>
          )}
        </div>
        <div className="stack" style={{ gap: 8 }}>
          <span className="micro">Analyst views</span>
          {a.recommendations.length ? <RecBars months={a.recommendations} /> : <Empty>No analyst ratings.</Empty>}
        </div>
        <div className="stack" style={{ gap: 0 }}>
          <span className="micro">Last reports</span>
          {a.earnings.length === 0 ? (
            <Empty>No past reports.</Empty>
          ) : (
            <div className="list">
              {a.earnings.map((e) => (
                <Row
                  key={e.period}
                  lead={<span className="monogram">{`Q${e.quarter || "?"}`}</span>}
                  title={quarterLabel(e.year, e.quarter)}
                  meta={`EPS $${fixed(e.actual)} vs $${fixed(e.estimate)} expected`}
                  value={<Return v={e.surprise_pct} />}
                  sub="surprise"
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </Card>
  );
}

// ---------- news ----------

function NewsCard({ ticker }: { ticker: string }) {
  const q = useNews(ticker);
  if (q.isPending) return <Card label="News this week"><SkeletonRows n={5} /></Card>;
  if (q.isError) return <Card label="News this week"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const items = linkable(q.data.items);
  return (
    <Card label="News this week" right={<Fresh f={q.data.freshness} />}>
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

// ---------- peers ----------

function PeersCard({ ticker }: { ticker: string }) {
  const q = usePeers(ticker);
  if (q.isPending) return <Card label="Similar companies"><SkeletonRows n={4} /></Card>;
  if (q.isError) return <Card label="Similar companies"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  return (
    <Card label="Similar companies" right={<Fresh f={q.data.freshness} />}>
      {q.data.peers.length === 0 ? (
        <Empty>Finnhub lists no similar companies.</Empty>
      ) : (
        <ShowMore items={q.data.peers} n={6}>
          {(p) => (
            <Row
              key={p.ticker}
              href={`/research/${encodeURIComponent(p.ticker)}`}
              lead={<Monogram ticker={p.ticker} />}
              title={p.ticker}
              meta={p.allowed ? (p.name ?? "Allowed in the game") : "Not allowed in the game"}
            />
          )}
        </ShowMore>
      )}
    </Card>
  );
}

// ---------- insiders + filings ----------

const monthShort = (m: string) =>
  new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" }).format(new Date(`${m}T00:00:00Z`));
const monthYear = (m: string) =>
  new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(`${m}T00:00:00Z`));

/** Insiders' monthly buying vs selling over the last 12 months (Finnhub's MSPR). */
function Sentiment({ ticker }: { ticker: string }) {
  const q = useInsiderSentiment(ticker);
  if (q.isPending) return <Skeleton h={64} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  const months = q.data.months;
  if (months.length === 0) return <span className="meta">No insider buying or selling in the last 12 months.</span>;
  const s = sentimentSummary(months);
  return (
    <div className="stack" style={{ gap: 8 }}>
      <ColumnBars
        label="Insider buying versus selling by month, from −100 (only selling) to 100 (only buying)"
        values={false}
        domain={[-100, 100]}
        columns={months.map((m) => ({
          key: m.month,
          label: monthShort(m.month),
          value: Number(m.mspr),
          text: `${monthYear(m.month)} ${fixed(m.mspr, 0)}, net ${signedInt(m.change)} shares`,
        }))}
      />
      <span className="meta">
        {s.net === 0 ? "No net change" : `Net ${s.net > 0 ? "bought" : "sold"} ${compact(Math.abs(s.net))} shares`} over
        12 months: {s.buying} {s.buying === 1 ? "month" : "months"} mostly buying, {s.selling} mostly selling.
        Bars run from −100 (only selling) to +100 (only buying).
      </span>
    </div>
  );
}

function InsidersCard({ ticker }: { ticker: string }) {
  const q = useInsiders(ticker);
  return (
    <Card label="Insiders" right={q.data ? <Fresh f={q.data.freshness} /> : undefined}>
      <div className="stack" style={{ gap: 20 }}>
        <div className="stack" style={{ gap: 8 }}>
          <span className="micro">Buying vs selling, by month</span>
          <Sentiment ticker={ticker} />
        </div>
        <div className="stack" style={{ gap: 0 }}>
          <span className="micro">Latest trades</span>
          <Trades q={q} />
        </div>
      </div>
    </Card>
  );
}

function Trades({ q }: { q: ReturnType<typeof useInsiders> }) {
  if (q.isPending) return <SkeletonRows n={4} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  return (
    <>
      {q.data.trades.length === 0 ? (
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
    </>
  );
}

function FilingsCard({ ticker }: { ticker: string }) {
  const q = useFilings(ticker);
  if (q.isPending) return <Card label="SEC filings"><SkeletonRows n={4} /></Card>;
  if (q.isError) return <Card label="SEC filings"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  return (
    <Card label="SEC filings" right={<Fresh f={q.data.freshness} />}>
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
