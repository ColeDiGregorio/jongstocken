// The market strip across the top of every page: S&P 500, Dow, Nasdaq and crude oil, like a
// newspaper's markets bar. Display only, from Research (context/RESEARCH_PLAN.md "Market strip").
// The free Finnhub key can't quote the indices or oil futures, so ETFs stand in (SPY, DIA, QQQ,
// USO): the % change follows the index closely; the price shown is the ETF's.
// It scrolls slowly like a ticker so nothing is cut off: the items are drawn four times and
// the track slides by half, so the loop has no seam. Hover or keyboard focus pauses it.
import { Link } from "react-router";

import { type IndexQuote, type LiveTrade, useIndexes, useLivePrices } from "../api/research";
import { pct, price, sign, when } from "../lib/format";
import { livePrice, stockHref } from "../lib/research";
import { useTickFlash } from "../screens/research/parts";
import { Return, Skeleton } from "./ui";

const NO_TICKERS: string[] = [];
// Four copies; the track slides by half (two copies), so the loop is seamless and one half
// (about 2000 px) is always wider than the bar, leaving no gap on wide screens.
const COPIES = [0, 1, 2, 3];

function Item({ q, trade, copy }: { q: IndexQuote; trade: LiveTrade | undefined; copy: boolean }) {
  const now = livePrice(q, trade);
  const flash = useTickFlash(now.price, now.live);
  const s = sign(now.change_pct);
  const dir = s > 0 ? "up" : s < 0 ? "down" : "flat";
  const label = `${q.label}: ${now.change_pct === null ? "no quote" : `${dir} ${pct(now.change_pct)} today`}. Tracked by ${q.ticker}, an ETF, at ${price(now.price)}.`;
  return (
    <Link to={stockHref(q.ticker)} className="ms-item" aria-label={label} tabIndex={copy ? -1 : undefined} title={`Tracked by ${q.ticker}, an ETF. The price is ${q.ticker}'s, not the index level.`}>
      <span className="ms-label">{q.label}</span>
      <span className="ms-change">
        <Return v={now.change_pct} strong />
      </span>
      <span className="ms-etf">
        <span className="mono">{q.ticker}</span>{" "}
        <span key={flash.seq} className={flash.dir ? `tick-${flash.dir}` : undefined}>
          {price(now.price)}
        </span>
      </span>
    </Link>
  );
}

export default function MarketStrip({ inline = false }: { inline?: boolean }) {
  const q = useIndexes();
  const tickers = q.data ? q.data.items.map((i) => i.ticker) : NO_TICKERS;
  const live = useLivePrices(tickers);

  // Research off or Finnhub down: no strip (game screens never show a Research error).
  if (q.isError) return null;
  const wrapCls = inline ? "market-strip market-strip-inline" : "market-strip";
  if (q.isPending)
    return (
      <section className={wrapCls} aria-label="Markets" aria-busy="true">
        <div className="market-strip-inner">
          {[0, 1, 2, 3].map((i) => (
            <span key={i} className="ms-item ms-skeleton">
              <Skeleton h={12} w={72} />
            </span>
          ))}
        </div>
      </section>
    );

  const items = q.data.items;
  const anyLive = items.some((i) => livePrice(i, live.get(i.ticker)).live);
  const latest = items.map((i) => i.quote_time).filter((t): t is string => t !== null).sort().at(-1);
  return (
    <section className={wrapCls} aria-label="Markets">
      <div className="market-strip-inner">
        <div className="ms-viewport">
          <div className="ms-track">
            {COPIES.map((n) => {
              const copy = n > 0; // copies only fill the loop: hidden from screen readers and tabbing
              return (
                <div key={n} className="ms-group" aria-hidden={copy || undefined} inert={copy}>
                  {items.map((i) => (
                    <Item key={i.key} q={i} trade={live.get(i.ticker)} copy={copy} />
                  ))}
                </div>
              );
            })}
          </div>
        </div>
        <span className="ms-status meta">
          {anyLive ? (
            <span className="ms-live">Live</span>
          ) : latest ? (
            `As of ${when(latest)} ET`
          ) : null}
        </span>
      </div>
    </section>
  );
}
