// "Weekly returns": one row per week (newest on top), a dot per player, winner ringed.
import { useEffect, useRef, useState } from "react";

import { pct } from "../../lib/format";

export interface DotWeek {
  key: string;
  label: string;
  dots: { key: string; name: string; color: string; value: number; winner: boolean }[];
}

const LEFT = 88;
const RIGHT = 16;
const ROW = 30;
const TOP = 8;

/** Drawn at the card's real width, so 11px labels stay 11px on a phone. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => e && setWidth(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

export function WeeklyDots({ weeks }: { weeks: DotWeek[] }) {
  const [ref, W] = useWidth();
  const values = weeks.flatMap((w) => w.dots.map((d) => d.value));
  if (values.length === 0) return null;
  const max = Math.max(0.01, ...values.map(Math.abs)) * 1.1;
  const x = (v: number) => LEFT + ((v + max) / (2 * max)) * (W - LEFT - RIGHT);
  const h = TOP + weeks.length * ROW + 22;
  return (
    <div className="dots" ref={ref}>
      <svg width={W} height={h} viewBox={`0 0 ${W} ${h}`} role="img" aria-label="Each week's returns per player">
        {weeks.map((w, i) => (
          <line key={w.key} x1={LEFT} x2={W - RIGHT} y1={TOP + i * ROW + ROW / 2} y2={TOP + i * ROW + ROW / 2} stroke="var(--divider)" />
        ))}
        <line x1={x(0)} x2={x(0)} y1={TOP} y2={h - 22} stroke="var(--text-muted)" strokeOpacity="0.5" />
        {weeks.map((w, i) => {
          const y = TOP + i * ROW + ROW / 2;
          // rows pop in top to bottom; past ~12 rows they all go together
          const delay = { animationDelay: `${80 + Math.min(i, 12) * 40}ms` };
          return (
            <g key={w.key} className="dot-row">
              <rect className="dot-hit" x={0} y={y - ROW / 2 + 2} width={W} height={ROW - 4} rx={6} />
              <text x={0} y={y + 4} fontSize="11" fill="var(--text-muted)">{w.label}</text>
              {w.dots.map((d) => (
                <g key={d.key}>
                  <title>{`${d.name} ${pct(d.value)}${d.winner ? " (won)" : ""}`}</title>
                  {d.winner && <circle cx={x(d.value)} cy={y} r={8.5} fill="none" stroke={d.color} strokeWidth="1.5" style={delay} />}
                  <circle cx={x(d.value)} cy={y} r={5} fill={d.color} stroke="var(--surface)" strokeWidth="1.5" style={delay} />
                </g>
              ))}
            </g>
          );
        })}
        {[-max, 0, max].map((v) => (
          <text key={v} x={x(v)} y={h - 6} fontSize="11" fill="var(--text-muted)" textAnchor={v < 0 ? "start" : v > 0 ? "end" : "middle"}>
            {pct(v)}
          </text>
        ))}
      </svg>
    </div>
  );
}
