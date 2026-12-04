import { hasResults, useWeeklyMany, useWeeks } from "../api/hooks";
import type { WeeklyStandings } from "../api/types";
import { WeeklyDots } from "../components/charts/WeeklyDots";
import { Badge, Card, Empty, ErrorNote, Return, Row, SkeletonRows } from "../components/ui";
import { WheelTick } from "../components/WheelParts";
import { range } from "../lib/format";
import { playerColor } from "../lib/players";
import { WHEEL_COLOR, WHEEL_NAME, weekLine } from "../lib/wheel";

const STATUS: Record<string, [string, "info" | "warn" | "neutral"]> = {
  open: ["Open", "info"],
  locked: ["Running", "info"],
  void: ["Void", "neutral"],
};

export default function History() {
  const weeks = useWeeks();
  const done = (weeks.data ?? []).filter(hasResults);
  const results = useWeeklyMany(done);
  const byId = new Map<number, WeeklyStandings>();
  results.forEach((r, i) => r.data && byId.set(done[i]!.id, r.data));

  const dots = done
    .map((w) => byId.get(w.id))
    .filter((s): s is WeeklyStandings => Boolean(s) && !s!.void)
    .map((s) => ({
      key: String(s.week.id),
      label: range(s.week.start_date, s.week.end_date),
      dots: s.results
        .filter((r) => r.effective_return_pct !== null)
        .map((r) => ({
          key: String(r.participant.id),
          name: r.participant.display_name,
          color: playerColor(r.participant.id),
          value: Number(r.effective_return_pct),
          winner: r.is_winner,
        })),
      reference: s.wheel.status === "spun" && s.wheel.return_pct !== null ? Number(s.wheel.return_pct) : null,
    }));
  const anyWheel = dots.some((w) => w.reference !== null);
  const people = [...new Map(dots.flatMap((w) => w.dots.map((d) => [d.key, d] as const))).values()];

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">History</h1>
      </div>
      <div className="grid">
        {done.length === 0 && weeks.isSuccess && (
          <Card label="Weekly returns">
            <Empty>The chart starts once the first week's results are in.</Empty>
          </Card>
        )}
        {dots.length > 0 && (
          <Card label="Weekly returns">
            <WeeklyDots weeks={dots} reference={{ name: WHEEL_NAME, color: WHEEL_COLOR }} />
            <div className="legend">
              {people.map((d) => (
                <span key={d.key}><i className="dot" style={{ background: d.color }} />{d.name}</span>
              ))}
              <span><svg width="14" height="14" aria-hidden><circle cx="7" cy="7" r="5.5" fill="none" stroke="var(--text-muted)" strokeWidth="1.5" /></svg>Winner</span>
              {anyWheel && <span><WheelTick />{WHEEL_NAME}</span>}
            </div>
          </Card>
        )}
        <Card label="Weeks">
          {weeks.isPending ? <SkeletonRows /> : weeks.isError ? <ErrorNote error={weeks.error} retry={() => weeks.refetch()} /> : weeks.data.length === 0 ? (
            <Empty>No weeks yet.</Empty>
          ) : (
            <div className="list">
              {weeks.data.map((w) => {
                const s = byId.get(w.id);
                const st = STATUS[w.status];
                const winners = s?.winners.map((p) => p.display_name).join(" & ");
                const best = s?.results[0];
                return (
                  <Row
                    key={w.id}
                    href={`/history/${w.id}`}
                    lead={<span className="rank">{w.id}</span>}
                    title={<>{range(w.start_date, w.end_date)}{st && <Badge kind={st[1]}>{st[0]}</Badge>}{s && s.missed.length > 0 && <Badge kind="warn">{s.missed.length} missed</Badge>}</>}
                    meta={winners ? [`Won by ${winners}`, s && weekLine(s)].filter(Boolean).join(" · ") : w.status === "final" ? "Loading…" : w.status === "void" ? "Nobody picked" : "Results after the week ends"}
                    value={best && !s?.void ? <Return v={best.effective_return_pct} /> : undefined}
                    sub={best && !s?.void ? best.ticker ?? undefined : undefined}
                  />
                );
              })}
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
