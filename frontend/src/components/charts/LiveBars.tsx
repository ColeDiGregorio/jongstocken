// Zero-centered diverging live race chart with vertical dashed Wheel reference line
// (context/REDESIGN_PLAN.md §5A, RD-D8).
import type { ReactNode } from "react";
import { Link } from "react-router";

import { pct, sign } from "../../lib/format";
import { divergingGeometry } from "../../lib/today";
import { Return } from "../ui";

export interface BarDatum {
  key: string;
  label: string;
  ticker: string;
  color: string;
  value: number | null;
  href?: string;
  isMe?: boolean;
  meta?: ReactNode;
  badges?: ReactNode;
}

export function LiveBars({
  data,
  wheelValue = null,
}: {
  data: BarDatum[];
  wheelValue?: number | null;
}) {
  if (data.length === 0) return null;
  const { zero, pos, wheelPos } = divergingGeometry(
    data.map((d) => d.value),
    wheelValue,
  );
  const hasAny = data.some((d) => d.value !== null) || wheelValue !== null;

  return (
    <div
      className="race"
      aria-label={`Live race: ${data.map((d) => `${d.label} ${d.ticker} ${pct(d.value)}`).join(", ")}`}
    >
      {hasAny && (
        <div className="race-axis" aria-hidden>
          <span className="race-axis-zero mono" style={{ left: `${zero}%` }}>
            0%
          </span>
          {wheelPos !== null && wheelValue !== null && (
            <span className="race-axis-wheel mono" style={{ left: `${wheelPos}%` }}>
              Wheel {pct(wheelValue)}
            </span>
          )}
        </div>
      )}

      <div className="race-rows">
        {data.map((d, i) => {
          const v = d.value;
          const s = sign(v);
          const left = v === null ? zero : Math.min(pos(v), zero);
          const width = v === null ? 0 : Math.abs(pos(v) - zero);
          const barColor = s > 0 ? "var(--gain)" : s < 0 ? "var(--loss)" : "var(--rule-strong)";

          const inner = (
            <>
              <div className="race-top">
                <div className="race-who">
                  <i className="dot" style={{ background: d.color }} aria-hidden />
                  <span className="strong">{d.label}</span>
                  {d.isMe && <span className="meta">(You)</span>}
                  <span className="mono strong race-ticker">{d.ticker}</span>
                  {d.badges}
                </div>
                <span className="race-val">
                  <Return v={v} strong />
                </span>
              </div>

              {hasAny && (
                <div className="race-track" aria-hidden>
                  <div className="race-zero" style={{ left: `${zero}%` }} />
                  {wheelPos !== null && (
                    <div className="race-wheel-line" style={{ left: `${wheelPos}%` }} />
                  )}
                  {v !== null && (
                    <div
                      className="race-bar"
                      style={{
                        left: `${left}%`,
                        width: `${Math.max(width, 0.8)}%`,
                        background: barColor,
                        transformOrigin: v < 0 ? "right" : "left",
                        animationDelay: `${80 + i * 70}ms`,
                      }}
                    />
                  )}
                </div>
              )}

              {d.meta && <div className="race-meta meta">{d.meta}</div>}
            </>
          );

          return d.href ? (
            <Link key={d.key} to={d.href} className="race-row">
              {inner}
            </Link>
          ) : (
            <div key={d.key} className="race-row">
              {inner}
            </div>
          );
        })}
      </div>
    </div>
  );
}
