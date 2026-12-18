import { Link, useNavigate } from "react-router";

import { hasResults, useWeeklyMany, useWeeks } from "../api/hooks";
import type { WeeklyStandings } from "../api/types";
import { WheelTick } from "../components/WheelParts";
import { WeeklyDots } from "../components/charts/WeeklyDots";
import { Badge, Card, Empty, ErrorNote, Return, SkeletonRows } from "../components/ui";
import { range } from "../lib/format";
import { playerColor } from "../lib/players";
import { WHEEL_COLOR, WHEEL_NAME, weekLine } from "../lib/wheel";
import { WeekDetailPanel } from "./WeekDetail";

const STATUS: Record<string, [string, "info" | "warn" | "neutral"]> = {
  open: ["Open", "info"],
  locked: ["Running", "info"],
  void: ["Void", "neutral"],
};

export function HistoryMasterDetail({
  selectedWeekId,
  drillDown = false,
}: {
  selectedWeekId: number | null;
  drillDown?: boolean;
}) {
  const navigate = useNavigate();
  const weeks = useWeeks();
  const done = (weeks.data ?? []).filter(hasResults);
  const results = useWeeklyMany(done);
  const byId = new Map<number, WeeklyStandings>();
  results.forEach((r, i) => r.data && byId.set(done[i]!.id, r.data));

  // On desktop, default the right pane to the newest week when visiting /history directly.
  const activeId = selectedWeekId ?? weeks.data?.[0]?.id ?? null;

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

  const selectWeek = (weekId: number) => {
    navigate(`/history/${weekId}`);
  };

  return (
    <>
      <div className="page-head">
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Weekly archive</span>
          <h1 className="page-title">History</h1>
        </div>
        {drillDown && (
          <Link to="/history" className="btn small history-back-mobile">
            ← Back to History
          </Link>
        )}
      </div>

      <div className={`history-split${drillDown ? " is-drilldown" : ""}`}>
        {/* Left 6 cols: Weekly Returns Dot Plot + Weeks Archive */}
        <div className="history-list-pane">
          {done.length === 0 && weeks.isSuccess && (
            <Card flat label="Weekly returns">
              <Empty>The chart starts once the first week's results are in.</Empty>
            </Card>
          )}
          {dots.length > 0 && (
            <Card flat label="Weekly returns">
              <WeeklyDots
                weeks={dots}
                reference={{ name: WHEEL_NAME, color: WHEEL_COLOR }}
                selectedKey={activeId !== null ? String(activeId) : null}
                onSelect={(k) => selectWeek(Number(k))}
              />
              <div className="legend">
                {people.map((d) => (
                  <span key={d.key}><i className="dot" style={{ background: d.color }} />{d.name}</span>
                ))}
                <span>
                  <svg width="14" height="14" aria-hidden>
                    <circle cx="7" cy="7" r="5.5" fill="none" stroke="var(--text-muted)" strokeWidth="1.5" />
                  </svg>
                  Winner
                </span>
                {anyWheel && <span><WheelTick />{WHEEL_NAME}</span>}
              </div>
            </Card>
          )}

          <Card flat label="Weeks archive">
            {weeks.isPending ? (
              <SkeletonRows />
            ) : weeks.isError ? (
              <ErrorNote error={weeks.error} retry={() => weeks.refetch()} />
            ) : weeks.data.length === 0 ? (
              <Empty>No weeks yet.</Empty>
            ) : (
              <div className="list">
                {weeks.data.map((w) => {
                  const s = byId.get(w.id);
                  const st = STATUS[w.status];
                  const winners = s?.winners.map((p) => p.display_name).join(" & ");
                  const best = s?.results[0];
                  const isSelected = activeId === w.id;
                  return (
                    <Link
                      key={w.id}
                      to={`/history/${w.id}`}
                      className={`lrow archive-row${isSelected ? " selected" : ""}`}
                    >
                      <span className="rank mono">W{w.id}</span>
                      <div className="lrow-body">
                        <span className="lrow-title">
                          {range(w.start_date, w.end_date)}
                          {st && <Badge kind={st[1]}>{st[0]}</Badge>}
                          {s && s.missed.length > 0 && <Badge kind="warn">{s.missed.length} missed</Badge>}
                        </span>
                        <span className="meta">
                          {winners
                            ? [`Won by ${winners}`, s && weekLine(s)].filter(Boolean).join(" · ")
                            : w.status === "final"
                              ? "Loading…"
                              : w.status === "void"
                                ? "Nobody picked"
                                : "Results after the week ends"}
                        </span>
                      </div>
                      {best && !s?.void && (
                        <div className="lrow-value">
                          <span className="strong"><Return v={best.effective_return_pct} /></span>
                          {best.ticker && <span className="meta mono">{best.ticker}</span>}
                        </div>
                      )}
                    </Link>
                  );
                })}
              </div>
            )}
          </Card>
        </div>

        {/* Right 6 cols: Selected Week Detail (inline on Desktop >= 1024px; shown on Phone only on /history/:weekId) */}
        <div className="history-detail-pane">
          {activeId !== null ? (
            <WeekDetailPanel id={activeId} />
          ) : (
            <Card label="Week detail">
              <Empty>Select a week to inspect its results.</Empty>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

export default function History() {
  return <HistoryMasterDetail selectedWeekId={null} />;
}
