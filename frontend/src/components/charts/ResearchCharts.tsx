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

export interface Column {
  key: string;
  label: string; // under the column
  value: number;
  text: string; // the value as shown (under the label, and read out)
}

/** Columns around a zero line: one series in --accent, negatives in --loss. Oldest first.
 * `values` adds a row of numbers under the labels (leave it off when columns are narrow).
 * `domain` fixes the scale (e.g. [-100, 100]) instead of fitting it to the data. */
export function ColumnBars({ columns, label, values = true, domain }: {
  columns: Column[];
  label: string;
  values?: boolean;
  domain?: [number, number];
}) {
  const nums = columns.map((c) => c.value);
  const hi = domain ? domain[1] : Math.max(0, ...nums);
  const lo = domain ? domain[0] : Math.min(0, ...nums);
  const span = hi - lo || 1;
  const W = 100;
  const H = 64;
  const gap = 2.5;
  const bw = (W - gap * (columns.length - 1)) / columns.length;
  const y = (v: number) => ((hi - v) / span) * H;
  const grid = { gridTemplateColumns: `repeat(${columns.length}, 1fr)` };
  return (
    <div className="eps">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`${label}: ${columns.map((c) => `${c.label} ${c.text}`).join(", ")}`}
      >
        {columns.map((c, i) => (
          <rect
            key={c.key}
            x={i * (bw + gap)}
            y={Math.min(y(c.value), y(0))}
            width={bw}
            height={Math.max(Math.abs(y(c.value) - y(0)), 0.8)}
            rx={1.2}
            fill={c.value < 0 ? "var(--loss)" : "var(--accent)"}
            className={c.value < 0 ? "neg" : undefined}
            style={{ animationDelay: `${60 + i * 50}ms` }}
          >
            <title>{`${c.label}: ${c.text}`}</title>
          </rect>
        ))}
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="var(--border)" strokeWidth={0.6} vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="eps-labels" style={grid}>
        {columns.map((c) => (
          <span key={c.key} className="meta">{c.label}</span>
        ))}
      </div>
      {values && (
        <div className="eps-labels" style={grid}>
          {columns.map((c) => (
            <span key={c.key} className="meta strong" style={{ color: "var(--text)" }}>{c.text}</span>
          ))}
        </div>
      )}
    </div>
  );
}

/** Quarterly EPS as columns. Oldest first. */
export function EpsBars({ points }: { points: SeriesPoint[] }) {
  if (points.length < 2) return <p className="meta" style={{ margin: 0 }}>Not enough quarters to chart.</p>;
  const label = (p: string) => {
    const d = new Date(`${p}T00:00:00Z`);
    return `Q${Math.floor(d.getUTCMonth() / 3) + 1} ’${String(d.getUTCFullYear()).slice(2)}`;
  };
  return (
    <ColumnBars
      label="Earnings per share by quarter"
      columns={points.map((p) => ({ key: p.period, label: label(p.period), value: Number(p.value), text: fixed(p.value) }))}
    />
  );
}
