import { useMemo, useState } from "react";
import { Link } from "react-router";

import { ApiError } from "../api/client";
import { hasResults, useMe, useStandings, useWeekly, useWeeks, useWheelScoreboard } from "../api/hooks";
import type { Standing, StandingsTable, WeekSummary } from "../api/types";
import { Avatar, Badge, Card, Empty, ErrorNote, Return, Row, SkeletonRows, Tabs } from "../components/ui";
import { LostBadge, WheelTick, vsWords, wheelWeekMeta } from "../components/WheelParts";
import { day, money, monthName, pct, range } from "../lib/format";
import { stockHref } from "../lib/research";
import { WHEEL_NAME, WHEEL_REF, notComparedText, record } from "../lib/wheel";
import { WILDCARD_NAME } from "../lib/wildcard";

type Period = "weekly" | "monthly" | "overall";
type Metric = "sum" | "wins" | "value";

const METRICS: { value: Metric; label: string }[] = [
  { value: "sum", label: "Sum of %" },
  { value: "wins", label: "Wins" },
  { value: "value", label: "Picks value" },
];

export default function Standings() {
  const [period, setPeriod] = useState<Period>("overall");
  const weeks = useWeeks();
  const done = useMemo(() => (weeks.data ?? []).filter(hasResults), [weeks.data]);
  const months = useMemo(() => [...new Set(done.map((w) => w.month_key))], [done]);

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <h1 className="page-title">Standings</h1>
        <Tabs
          label="Period"
          value={period}
          onChange={setPeriod}
          options={[
            { value: "weekly", label: "Weekly" },
            { value: "monthly", label: "Monthly" },
            { value: "overall", label: "Overall" },
          ]}
        />
      </div>
      {weeks.isPending ? (
        <Card label="Standings"><SkeletonRows /></Card>
      ) : weeks.isError ? (
        <Card label="Standings"><ErrorNote error={weeks.error} retry={() => weeks.refetch()} /></Card>
      ) : done.length === 0 ? (
        <Card label="Standings">
          <Empty>No finished weeks yet. Standings start once week 1 ends{firstEnd(weeks.data)}.</Empty>
        </Card>
      ) : period === "weekly" ? (
        <WeeklyView weeks={done} />
      ) : period === "monthly" ? (
        <MonthlyView months={months} />
      ) : (
        <TableView period="overall" />
      )}
      <p className="meta" style={{ margin: "16px 0 0" }}>
        The {WILDCARD_NAME} side game has its own table: <Link className="text-link" to="/wildcard">{WILDCARD_NAME} points</Link>
      </p>
    </>
  );
}

const firstEnd = (weeks: WeekSummary[] | undefined) => {
  const first = weeks?.at(-1);
  return first ? ` (${day(first.end_date)})` : "";
};

function MonthlyView({ months }: { months: string[] }) {
  const [month, setMonth] = useState(months[0] ?? "");
  return (
    <div className="grid">
      {months.length > 1 && (
        <Tabs label="Month" value={month} onChange={setMonth} options={months.map((m) => ({ value: m, label: monthName(m) }))} />
      )}
      <TableView period="monthly" month={month} />
    </div>
  );
}

function TableView({ period, month }: { period: "overall" | "monthly"; month?: string }) {
  const [metric, setMetric] = useState<Metric>("sum");
  const q = useStandings(period, month);
  const title = period === "overall" ? "Overall" : month ? monthName(month) : "Month";
  const seg = <Tabs segmented label="Metric" value={metric} onChange={setMetric} options={METRICS} />;
  if (q.isPending) return <Card label={title}><SkeletonRows /></Card>;
  if (q.isError) {
    const pending = q.error instanceof ApiError && q.error.code === "prices_pending";
    return <Card label={title}>{pending ? <Empty>Waiting for the latest prices. Check back after 6 PM ET.</Empty> : <ErrorNote error={q.error} retry={() => q.refetch()} />}</Card>;
  }
  return (
    <div className="grid">
      <VsWheel scope={period === "overall" ? "overall" : month ?? ""} />
      <Card label={title} right={seg}>
        <Ranked table={q.data} metric={metric} />
        <p className="meta" style={{ margin: "12px 0 0" }}>
          {q.data.weeks.length} week{q.data.weeks.length === 1 ? "" : "s"} counted
          {q.data.weeks_not_final.length ? ` · ${q.data.weeks_not_final.length} awaiting results` : ""}
          {metric === "value" && q.data.valued_as_of ? ` · valued at the close ${day(q.data.valued_as_of)}` : ""}
        </p>
        {metric === "sum" && <WheelSumLine scope={period === "overall" ? "overall" : month ?? ""} />}
      </Card>
    </div>
  );
}

// ---------- the Wheel: a benchmark beside the standings, never ranked in them ----------

/** Each player's record against the Wheel (beat–lost–tied) and their edge over it in sum of %. */
export function VsWheel({ scope }: { scope: string }) {
  const q = useWheelScoreboard(scope);
  const me = useMe();
  const label = `vs ${WHEEL_REF}`;
  if (q.isPending) return <Card label={label}><SkeletonRows /></Card>;
  if (q.isError) return <Card label={label}><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const b = q.data;
  const n = b.weeks.length;
  const skipped = notComparedText(b);
  if (n === 0)
    return (
      <Card label={label}>
        <Empty>
          No weeks against {WHEEL_REF} yet{skipped ? ` (${skipped.toLowerCase()})` : ""}. Each week it lands on a random stock nobody picked.
        </Empty>
      </Card>
    );
  return (
    <Card label={label} right={<span className="meta">Beat–lost–tied · edge</span>}>
      <div className="list">
        {b.players.map((r) => (
          <Row
            key={r.participant.id}
            lead={<Avatar p={r.participant} />}
            title={<>{r.participant.display_name}{r.lost > r.beat && <Badge kind="warn">Losing to {WHEEL_REF}</Badge>}</>}
            meta={`${r.participant.id === me.data?.id ? "You · " : ""}${record(r)} in ${r.weeks} week${r.weeks === 1 ? "" : "s"}`}
            value={<Return v={r.edge} strong />}
            sub={`${pct(r.sum_return)} vs ${pct(r.wheel_sum_return)}`}
          />
        ))}
      </div>
      <p className="meta" style={{ margin: "12px 0 0" }}>
        Edge: your sum of weekly % minus {WHEEL_REF}'s over the same weeks. At least one of you beat it in{" "}
        {b.weeks_any_beat} of {n} week{n === 1 ? "" : "s"}
        {b.weeks_wheel_beat_all ? `; it beat all of you in ${b.weeks_wheel_beat_all}` : ""}.
        {skipped ? ` ${skipped}.` : ""}
      </p>
    </Card>
  );
}

/** The muted reference line under the Sum of % table: the Wheel's sum, not a rank. */
function WheelSumLine({ scope }: { scope: string }) {
  const q = useWheelScoreboard(scope);
  if (!q.data || q.data.weeks.length === 0) return null;
  const n = q.data.weeks.length;
  return (
    <p className="meta wheel-ref">
      <WheelTick />
      <span>{WHEEL_NAME}</span>
      <Return v={q.data.wheel_sum_return} />
      <span>over {n} week{n === 1 ? "" : "s"} · for reference, not ranked</span>
    </p>
  );
}

function Ranked({ table, metric }: { table: StandingsTable; metric: Metric }) {
  const me = useMe();
  const rows: Standing[] = metric === "sum" ? table.by_sum : metric === "wins" ? table.by_wins : table.by_picks_value;
  if (rows.length === 0) return <Empty>No finished weeks in this period yet.</Empty>;
  return (
    <div className="list">
      {rows.map((s) => {
        const you = s.participant.id === me.data?.id ? "You · " : "";
        const [value, sub] =
          metric === "sum"
            ? [<Return v={s.sum_return} strong />, `${s.wins} win${s.wins === 1 ? "" : "s"}`]
            : metric === "wins"
              ? [`${s.wins}`, pct(s.sum_return)]
              : [money(s.picks_value), <Return v={Number(s.dollars_in) ? Number(s.picks_gain) / Number(s.dollars_in) : 0} />];
        return (
          <Row
            key={s.participant.id}
            lead={<><span className="rank">{s.rank}</span><Avatar p={s.participant} /></>}
            title={<>{s.participant.display_name}{s.rank === 1 && <Badge kind="good">Leader</Badge>}</>}
            meta={`${you}${s.weeks} week${s.weeks === 1 ? "" : "s"}${metric === "value" ? ` · ${money(s.dollars_in)} in` : ""}`}
            value={value}
            sub={sub}
          />
        );
      })}
    </div>
  );
}

function WeeklyView({ weeks }: { weeks: WeekSummary[] }) {
  const [id, setId] = useState<number>(weeks[0]!.id);
  const q = useWeekly(id);
  const me = useMe();
  return (
    <div className="grid">
      <Tabs label="Week" value={String(id)} onChange={(v) => setId(Number(v))} options={weeks.slice(0, 8).map((w) => ({ value: String(w.id), label: range(w.start_date, w.end_date) }))} />
      <Card label={q.data ? `Week of ${range(q.data.week.start_date, q.data.week.end_date)}` : "Week"} right={q.data?.void ? <Badge kind="neutral">Void</Badge> : null}>
        {q.isPending ? <SkeletonRows /> : q.isError ? <ErrorNote error={q.error} retry={() => q.refetch()} /> : (
          <div className="list">
            {q.data.results.map((r, i) => (
              <Row
                key={r.participant.id}
                href={r.missed || !r.ticker ? undefined : stockHref(r.ticker)}
                lead={<><span className="rank">{i + 1}</span><Avatar p={r.participant} /></>}
                title={<>{r.participant.display_name}{r.is_winner && <Badge kind="good">Winner</Badge>}{r.missed && <Badge kind="warn">Missing</Badge>}<LostBadge v={r.vs_wheel} /></>}
                meta={[
                  r.participant.id === me.data?.id ? "You" : null,
                  r.missed ? "Missed: counted as the week's worst return" : r.ticker,
                  vsWords(r.vs_wheel),
                ].filter(Boolean).join(" · ")}
                value={<Return v={r.effective_return_pct} strong />}
              />
            ))}
          </div>
        )}
        {q.data && (
          <div className="meta wheel-ref">
            <WheelTick />
            <span>{WHEEL_NAME}{q.data.wheel.ticker && q.data.wheel.status === "spun" ? ` · ${q.data.wheel.ticker}` : ""}</span>
            {q.data.wheel.status === "spun" && q.data.wheel.return_pct !== null ? (
              <Return v={q.data.wheel.return_pct} />
            ) : (
              <span>{wheelWeekMeta(q.data.wheel)}</span>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
