// Pure CSS/SVG charts for the Research tearsheet (context/REDESIGN_PLAN.md §5F, RD-D7).
import { useState } from "react";

import type { EarningsQuarter, RecommendationMonth, SeriesPoint } from "../../api/research";
import { fixed, pct, plainPct, price } from "../../lib/format";
import { quarterLabel, rangePosition, recShares } from "../../lib/research";

/** 52-week price range gauge with exact Low, High, % from high, and inverted-ink pin. */
export function RangeBar({ low, high, current }: { low: string | null; high: string | null; current: string | null }) {
  const at = rangePosition(low, high, current);
  if (at === null) return <p className="meta" style={{ margin: 0 }}>No 52-week range yet.</p>;
  const hiNum = Number(high);
  const curNum = Number(current);
  const fromHigh = hiNum > 0 && Number.isFinite(curNum) ? (curNum - hiNum) / hiNum : null;
  const fromHighText =
    fromHigh === null ? null : Math.abs(fromHigh) < 0.0005 ? "At 52W high" : `${pct(fromHigh)} from high`;

  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row-between">
        <span className="meta mono">Now {price(current)}</span>
        {fromHighText && <span className="meta mono strong">{fromHighText}</span>}
      </div>
      <div
        className="range-track"
        role="img"
        aria-label={`Price ${price(current)} between the 52-week low ${price(low)} and high ${price(high)}`}
      >
        <div className="range-fill" style={{ width: `${at * 100}%` }} />
        <div className="range-mark" style={{ left: `${at * 100}%` }} />
      </div>
      <div className="row-between">
        <span className="meta mono">Low {price(low)}</span>
        <span className="meta mono">High {price(high)}</span>
      </div>
    </div>
  );
}

/** Wall St Consensus stacked Buy/Hold/Sell bar with latest headline count + monthly trend. */
export function RecBars({ months }: { months: RecommendationMonth[] }) {
  const monthName = (p: string) =>
    new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" }).format(new Date(`${p}T00:00:00Z`));
  const latest = months[0] ? recShares(months[0]) : null;
  const total = latest ? latest.buy + latest.hold + latest.sell : 0;

  return (
    <div className="stack" style={{ gap: 10 }}>
      {latest && total > 0 && (
        <div className="row-between" style={{ alignItems: "baseline" }}>
          <span className="mono strong" style={{ fontSize: 13 }}>
            <span className="gain">{latest.buy} Buy</span> · {latest.hold} Hold ·{" "}
            <span className="loss">{latest.sell} Sell</span>
          </span>
          <span className="meta mono">{total} analysts</span>
        </div>
      )}
      {months.map((m) => {
        const s = recShares(m);
        return (
          <div className="rec-row" key={m.period}>
            <span className="meta mono">{monthName(m.period)}</span>
            <div
              className="rec-bar"
              role="img"
              aria-label={`${monthName(m.period)}: ${s.buy} buy, ${s.hold} hold, ${s.sell} sell`}
            >
              <span style={{ width: `${s.buyShare * 100}%`, background: "var(--gain)" }} />
              <span style={{ width: `${s.holdShare * 100}%`, background: "var(--rule)" }} />
              <span style={{ width: `${s.sellShare * 100}%`, background: "var(--loss)" }} />
            </div>
            <span className="meta mono" style={{ textAlign: "right" }}>{plainPct(s.buyShare)} buy</span>
          </div>
        );
      })}
      <div className="legend" style={{ marginTop: 0 }}>
        <span><i className="dot" style={{ background: "var(--gain)" }} />Buy</span>
        <span><i className="dot" style={{ background: "var(--rule)" }} />Hold</span>
        <span><i className="dot" style={{ background: "var(--loss)" }} />Sell</span>
      </div>
    </div>
  );
}

export interface Column {
  key: string;
  label: string; // under the column
  value: number;
  text: string; // printed under the label and in tooltip
  topText?: string | null; // optional YoY % or surprise printed above
}

/** Vertical columns around a zero line: positive in `--gain` (or ink), negative in `--loss`. */
export function ColumnBars({
  columns,
  label,
  values = true,
  domain,
  positiveColor = "var(--text)",
}: {
  columns: Column[];
  label: string;
  values?: boolean;
  domain?: [number, number];
  positiveColor?: string;
}) {
  const nums = columns.map((c) => c.value);
  const hi = domain ? domain[1] : Math.max(0, ...nums);
  const lo = domain ? domain[0] : Math.min(0, ...nums);
  const span = hi - lo || 1;
  const W = 100;
  const H = 72;
  const gap = 2.5;
  const bw = (W - gap * (columns.length - 1)) / columns.length;
  const y = (v: number) => ((hi - v) / span) * H;
  const grid = { gridTemplateColumns: `repeat(${columns.length}, 1fr)` };
  const hasTop = columns.some((c) => c.topText);

  return (
    <div className="eps">
      {hasTop && (
        <div className="eps-labels" style={{ ...grid, marginTop: 0, marginBottom: 4 }}>
          {columns.map((c) => (
            <span key={c.key} className="meta mono">{c.topText ?? ""}</span>
          ))}
        </div>
      )}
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
            height={Math.max(Math.abs(y(c.value) - y(0)), 1)}
            fill={c.value < 0 ? "var(--loss)" : positiveColor}
            className={c.value < 0 ? "neg" : undefined}
            style={{ animationDelay: `${60 + i * 50}ms` }}
          >
            <title>{`${c.label}: ${c.text}`}</title>
          </rect>
        ))}
        <line
          x1={0}
          x2={W}
          y1={y(0)}
          y2={y(0)}
          stroke="var(--rule-strong)"
          strokeWidth={1}
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <div className="eps-labels" style={grid}>
        {columns.map((c) => (
          <span key={c.key} className="meta mono">{c.label}</span>
        ))}
      </div>
      {values && (
        <div className="eps-labels" style={grid}>
          {columns.map((c) => (
            <span key={c.key} className="meta mono strong" style={{ color: "var(--text)" }}>{c.text}</span>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Paired Actual-vs-Estimate Quarterly EPS bars (clickable quarters updating the headline readout).
 * Falls back to single-series `EpsBars` if estimate data isn't available.
 */
export function PairedEpsBars({ earnings }: { earnings: EarningsQuarter[] }) {
  const ordered = [...earnings].reverse(); // oldest first
  const [selected, setSelected] = useState<number>(Math.max(0, ordered.length - 1));
  if (ordered.length === 0) return <p className="meta" style={{ margin: 0 }}>No past earnings reports.</p>;

  const safeIdx = Math.min(selected, ordered.length - 1);
  const focus = ordered[safeIdx]!;
  const vals = ordered.flatMap((e) => [e.actual, e.estimate].filter((v): v is string => v !== null).map(Number));
  const hi = Math.max(0, ...vals, 0.01) * 1.12;
  const lo = Math.min(0, ...vals) * 1.12;
  const span = hi - lo || 1;
  const zeroPct = (hi / span) * 100;
  const toPct = (v: number) => ((hi - v) / span) * 100;

  const focusBeat =
    focus.actual !== null && focus.estimate !== null ? Number(focus.actual) >= Number(focus.estimate) : null;

  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="eps-readout">
        <span className="mono strong">{quarterLabel(focus.year, focus.quarter)}:</span>{" "}
        <span className="mono">
          Actual {focus.actual !== null ? `$${fixed(focus.actual)}` : "—"} vs Est{" "}
          {focus.estimate !== null ? `$${fixed(focus.estimate)}` : "—"}
        </span>
        {focus.surprise_pct !== null && (
          <span className={`mono strong ${focusBeat ? "gain" : "loss"}`}>
            {" "}· {focusBeat ? "BEAT" : "MISS"} {pct(focus.surprise_pct)}
          </span>
        )}
      </div>

      <div
        className="paired-eps"
        style={{ gridTemplateColumns: `repeat(${ordered.length}, minmax(0, 1fr))` }}
        role="listbox"
        aria-label="Quarterly EPS actual versus estimate"
      >
        {ordered.map((e, idx) => {
          const est = e.estimate !== null ? Number(e.estimate) : null;
          const act = e.actual !== null ? Number(e.actual) : null;
          const beat = act !== null && est !== null ? act >= est : act !== null ? act >= 0 : true;
          const isSel = idx === safeIdx;
          const estTop = est !== null ? Math.min(toPct(est), zeroPct) : zeroPct;
          const estH = est !== null ? Math.max(Math.abs(toPct(est) - zeroPct), 2) : 0;
          const actTop = act !== null ? Math.min(toPct(act), zeroPct) : zeroPct;
          const actH = act !== null ? Math.max(Math.abs(toPct(act) - zeroPct), 2) : 0;

          return (
            <button
              key={e.period}
              type="button"
              role="option"
              aria-selected={isSel}
              className={`paired-col${isSel ? " active" : ""}`}
              onClick={() => setSelected(idx)}
              onMouseEnter={() => setSelected(idx)}
            >
              <span className={`meta mono ${e.surprise_pct !== null ? (beat ? "gain" : "loss") : ""}`}>
                {e.surprise_pct !== null ? pct(e.surprise_pct) : "—"}
              </span>
              <div className="paired-plot" aria-hidden>
                <div className="paired-zero" style={{ top: `${zeroPct}%` }} />
                {est !== null && (
                  <div className="paired-bar est" style={{ top: `${estTop}%`, height: `${estH}%` }} />
                )}
                {act !== null && (
                  <div
                    className={`paired-bar act ${beat ? "beat" : "miss"}`}
                    style={{ top: `${actTop}%`, height: `${actH}%` }}
                  />
                )}
              </div>
              <span className="meta mono strong">{quarterLabel(e.year, e.quarter)}</span>
            </button>
          );
        })}
      </div>

      <div className="legend" style={{ marginTop: 0 }}>
        <span><i className="paired-swatch est" />Estimate</span>
        <span><i className="dot" style={{ background: "var(--gain)" }} />Actual (Beat)</span>
        <span><i className="dot" style={{ background: "var(--loss)" }} />Actual (Miss)</span>
      </div>
    </div>
  );
}

/** Fallback single-series Quarterly EPS columns. Oldest first. */
export function EpsBars({ points }: { points: SeriesPoint[] }) {
  if (points.length < 2) return <p className="meta" style={{ margin: 0 }}>Not enough quarters to chart.</p>;
  const label = (p: string) => {
    const d = new Date(`${p}T00:00:00Z`);
    return `Q${Math.floor(d.getUTCMonth() / 3) + 1} ’${String(d.getUTCFullYear()).slice(2)}`;
  };
  return (
    <ColumnBars
      label="Earnings per share by quarter"
      positiveColor="var(--gain)"
      columns={points.map((p) => ({
        key: p.period,
        label: label(p.period),
        value: Number(p.value),
        text: `$${fixed(p.value)}`,
      }))}
    />
  );
}
