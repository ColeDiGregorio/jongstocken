// "Weekly returns": one row per week (newest on top), a dot per player, winner ringed, and an
// optional reference mark per week (the Wheel's return: a short dashed vertical tick, never a dot).
import { useEffect, useRef, useState } from "react";

import { pct } from "../../lib/format";

export interface DotWeek {
  key: string;
  label: string;
  dots: { key: string; name: string; color: string; value: number; winner: boolean }[];
  reference?: number | null;
}

/** Name and color of the per-week reference mark. */
export interface DotReference {
  name: string;
  color: string;
}

const LEFT = 92;
const RIGHT = 16;
const ROW = 32;
const TOP = 8;

/** Drawn at the card's real width, so 11px labels stay 11px on a phone. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(540);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => e && setWidth(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

export function WeeklyDots({
  weeks,
  reference,
  selectedKey,
  onSelect,
}: {
  weeks: DotWeek[];
  reference?: DotReference;
  selectedKey?: string | null;
  onSelect?: (key: string) => void;
}) {
  const [ref, W] = useWidth();
  const values = weeks.flatMap((w) => [
    ...w.dots.map((d) => d.value),
    ...(reference && w.reference != null ? [w.reference] : []),
  ]);
  if (values.length === 0) return null;
  const max = Math.max(0.01, ...values.map(Math.abs)) * 1.1;
  const x = (v: number) => LEFT + ((v + max) / (2 * max)) * (W - LEFT - RIGHT);
  const h = TOP + weeks.length * ROW + 22;

  return (
    <div className="dots" ref={ref}>
      <svg
        width={W}
        height={h}
        viewBox={`0 0 ${W} ${h}`}
        role="img"
        aria-label={`Each week's returns per player${reference ? `, with ${reference.name} as a dashed mark` : ""}`}
      >
        {weeks.map((w, i) => (
          <line
            key={w.key}
            x1={LEFT}
            x2={W - RIGHT}
            y1={TOP + i * ROW + ROW / 2}
            y2={TOP + i * ROW + ROW / 2}
            stroke="var(--rule)"
          />
        ))}
        <line x1={x(0)} x2={x(0)} y1={TOP} y2={h - 22} stroke="var(--rule-strong)" strokeWidth="1.25" />

        {weeks.map((w, i) => {
          const y = TOP + i * ROW + ROW / 2;
          const isSelected = selectedKey === w.key;
          const delay = { animationDelay: `${60 + Math.min(i, 12) * 35}ms` };
          return (
            <g
              key={w.key}
              className={`dot-row${isSelected ? " selected" : ""}${onSelect ? " clickable" : ""}`}
              onClick={onSelect ? () => onSelect(w.key) : undefined}
              role={onSelect ? "button" : undefined}
              tabIndex={onSelect ? 0 : undefined}
              onKeyDown={
                onSelect
                  ? (e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelect(w.key);
                      }
                    }
                  : undefined
              }
            >
              <rect
                className="dot-hit"
                x={0}
                y={y - ROW / 2 + 1}
                width={W}
                height={ROW - 2}
              />
              {isSelected && (
                <rect x={0} y={y - ROW / 2 + 1} width={3} height={ROW - 2} fill="var(--claret)" />
              )}
              <text
                x={8}
                y={y + 4}
                fontSize="11"
                fontFamily="var(--font-mono)"
                fontWeight={isSelected ? "600" : "400"}
                fill={isSelected ? "var(--text)" : "var(--text-muted)"}
              >
                {w.label}
              </text>
              {reference && w.reference != null && (
                <line
                  x1={x(w.reference)}
                  x2={x(w.reference)}
                  y1={y - 9}
                  y2={y + 9}
                  stroke={reference.color}
                  strokeWidth="2"
                  strokeDasharray="3 2"
                >
                  <title>{`${reference.name} ${pct(w.reference)}`}</title>
                </line>
              )}
              {w.dots.map((d) => (
                <g key={d.key}>
                  <title>{`${d.name} ${pct(d.value)}${d.winner ? " (won)" : ""}`}</title>
                  {d.winner && (
                    <circle
                      cx={x(d.value)}
                      cy={y}
                      r={8.5}
                      fill="none"
                      stroke={d.color}
                      strokeWidth="1.5"
                      style={delay}
                    />
                  )}
                  <circle
                    cx={x(d.value)}
                    cy={y}
                    r={5}
                    fill={d.color}
                    stroke="var(--surface)"
                    strokeWidth="1.5"
                    style={delay}
                  />
                </g>
              ))}
            </g>
          );
        })}

        {[-max, 0, max].map((v) => (
          <text
            key={v}
            x={x(v)}
            y={h - 6}
            fontSize="11"
            fontFamily="var(--font-mono)"
            fill="var(--text-muted)"
            textAnchor={v < 0 ? "start" : v > 0 ? "end" : "middle"}
          >
            {pct(v)}
          </text>
        ))}
      </svg>
    </div>
  );
}
