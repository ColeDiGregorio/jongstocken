// "This week, live": each player's return so far as a bar around a zero line.
import { pct } from "../../lib/format";

export interface BarDatum {
  key: string;
  label: string;
  color: string;
  value: number | null;
}

export function LiveBars({ data }: { data: BarDatum[] }) {
  const values = data.map((d) => d.value).filter((v): v is number => v !== null);
  if (values.length === 0) return null;
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  const span = Math.max(hi - lo, 0.01) * 1.08;
  const at = (v: number) => ((v - lo) / span) * 100;
  const zero = at(0);
  return (
    <div className="bars" role="img" aria-label={data.map((d) => `${d.label} ${pct(d.value)}`).join(", ")}>
      {data.map((d, i) => {
        const v = d.value;
        const left = v === null ? zero : Math.min(at(v), zero);
        const width = v === null ? 0 : Math.abs(at(v) - zero);
        return (
          <div className="bar-row" key={d.key}>
            <span className="meta strong" style={{ color: "var(--text)" }}>{d.label}</span>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{
                  left: `${left}%`,
                  width: `${Math.max(width, 0.6)}%`,
                  background: d.color,
                  opacity: v === null ? 0.25 : 1,
                  // grow out of the zero line, one bar after another
                  transformOrigin: v !== null && v < 0 ? "right" : "left",
                  animationDelay: `${120 + i * 90}ms`,
                }}
              />
              <div className="bar-zero" style={{ left: `${zero}%` }} />
            </div>
            <span className="meta" style={{ textAlign: "right" }}>{pct(v)}</span>
          </div>
        );
      })}
    </div>
  );
}
