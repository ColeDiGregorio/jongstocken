// Small charts for the Research stock page. Each takes plain data (context/DESIGN.md, "Charts").
import type { RecommendationMonth, SeriesPoint } from "../../api/research";
import { fixed, plainPct, price } from "../../lib/format";
import { rangePosition, recShares } from "../../lib/research";

/** 52-week range: a track from low to high with today's price marked. */
export function RangeBar({ low, high, current }: { low: string | null; high: string | null; current: string | null }) {
  const at = rangePosition(low, high, current);
  if (at === null) return <p className="meta" style={{ margin: 0 }}>No 52-week range yet.</p>;
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div
        className="range-track"
        role="img"
        aria-label={`Price ${price(current)} between the 52-week low ${price(low)} and high ${price(high)}`}
      >
        <div className="range-fill" style={{ width: `${at * 100}%` }} />
        <div className="range-mark" style={{ left: `${at * 100}%` }} />
      </div>
      <div className="row-between">
        <span className="meta">Low {price(low)}</span>
        <span className="meta">High {price(high)}</span>
      </div>
    </div>
  );
}

/** Analyst views per month: one stacked bar each, buy / hold / sell. Newest first. */
export function RecBars({ months }: { months: RecommendationMonth[] }) {
  const monthName = (p: string) =>
    new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" }).format(new Date(`${p}T00:00:00Z`));
  return (
    <div className="stack" style={{ gap: 10 }}>
      {months.map((m) => {
        const s = recShares(m);
        return (
          <div className="rec-row" key={m.period}>
            <span className="meta">{monthName(m.period)}</span>
            <div
              className="rec-bar"
              role="img"
              aria-label={`${monthName(m.period)}: ${s.buy} buy, ${s.hold} hold, ${s.sell} sell`}
            >
              <span style={{ width: `${s.buyShare * 100}%`, background: "var(--gain)" }} />
              <span style={{ width: `${s.holdShare * 100}%`, background: "var(--border)" }} />
              <span style={{ width: `${s.sellShare * 100}%`, background: "var(--loss)" }} />
            </div>
            <span className="meta" style={{ textAlign: "right" }}>{plainPct(s.buyShare)} buy</span>
          </div>
        );
      })}
      <div className="legend" style={{ marginTop: 0 }}>
        <span><i className="dot" style={{ background: "var(--gain)" }} />Buy</span>
        <span><i className="dot" style={{ background: "var(--border)" }} />Hold</span>
        <span><i className="dot" style={{ background: "var(--loss)" }} />Sell</span>
      </div>
    </div>
  );
}

/** Quarterly EPS as columns around a zero line (single series, --accent). Oldest first. */
export function EpsBars({ points }: { points: SeriesPoint[] }) {
  if (points.length < 2) return <p className="meta" style={{ margin: 0 }}>Not enough quarters to chart.</p>;
  const values = points.map((p) => Number(p.value));
  const hi = Math.max(0, ...values);
  const lo = Math.min(0, ...values);
  const span = hi - lo || 1;
  const W = 100;
  const H = 64;
  const gap = 2.5;
  const bw = (W - gap * (points.length - 1)) / points.length;
  const y = (v: number) => ((hi - v) / span) * H;
  const label = (p: string) => {
    const d = new Date(`${p}T00:00:00Z`);
    return `Q${Math.floor(d.getUTCMonth() / 3) + 1} ’${String(d.getUTCFullYear()).slice(2)}`;
  };
  return (
    <div className="eps">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`Earnings per share by quarter: ${points.map((p) => `${label(p.period)} ${fixed(p.value)}`).join(", ")}`}
      >
        {values.map((v, i) => (
          <rect
            key={points[i]!.period}
            x={i * (bw + gap)}
            y={Math.min(y(v), y(0))}
            width={bw}
            height={Math.max(Math.abs(y(v) - y(0)), 0.8)}
            rx={1.2}
            fill={v < 0 ? "var(--loss)" : "var(--accent)"}
          />
        ))}
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--border)" strokeWidth={0.6} vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="eps-labels" style={{ gridTemplateColumns: `repeat(${points.length}, 1fr)` }}>
        {points.map((p) => (
          <span key={p.period} className="meta">{label(p.period)}</span>
        ))}
      </div>
      <div className="eps-labels" style={{ gridTemplateColumns: `repeat(${points.length}, 1fr)` }}>
        {points.map((p) => (
          <span key={p.period} className="meta strong" style={{ color: "var(--text)" }}>{fixed(p.value)}</span>
        ))}
      </div>
    </div>
  );
}
