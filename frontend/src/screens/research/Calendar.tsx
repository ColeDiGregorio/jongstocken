// /research/calendar: earnings (allowed stocks only) and IPOs, by game week (Tue..Mon, the
// same weeks as the game; context/RESEARCH_PLAN.md, R3).
import { useSearchParams } from "react-router";

import { useCurrentWeek, useRunningWeek } from "../../api/hooks";
import { useEarningsCalendar, useGameWeeks, useIpoCalendar, type GameWeek } from "../../api/research";
import { Badge, Card, Empty, ErrorNote, Monogram, Row, SkeletonRows, Tabs } from "../../components/ui";
import { bigMoney, compact, day, money, range } from "../../lib/format";
import { groupEarnings, inWeek } from "../../lib/research";
import { Fresh, ResearchFooter, ShowMore } from "./parts";

type Kind = "earnings" | "ipo";
const WEEK_LABELS = ["This week", "Next week", "Week after"];

export default function Calendar() {
  const [params, setParams] = useSearchParams();
  const kind: Kind = params.get("show") === "ipo" ? "ipo" : "earnings";
  const index = Math.min(2, Math.max(0, Number(params.get("week")) || 0));
  const set = (k: Kind, i: number) =>
    setParams((p) => {
      p.set("show", k);
      p.set("week", String(i));
      return p;
    }, { replace: true });

  const weeks = useGameWeeks();
  const week = weeks.data?.[index];

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Game-week schedule · Tue to Mon</span>
          <h1 className="page-title">Calendar</h1>
        </div>
        <Tabs
          segmented
          label="Show"
          value={kind}
          onChange={(k) => set(k, index)}
          options={[
            { value: "earnings", label: "Earnings" },
            { value: "ipo", label: "IPOs" },
          ]}
        />
      </div>
      <div className="grid">
        <div className="stack" style={{ gap: 8 }}>
          <Tabs
            label="Game week"
            value={String(index)}
            onChange={(v) => set(kind, Number(v))}
            options={WEEK_LABELS.map((l, i) => ({ value: String(i), label: l }))}
          />
          {week && <WeekLine week={week} />}
        </div>
        {weeks.isPending ? (
          <Card><SkeletonRows n={5} /></Card>
        ) : weeks.isError ? (
          <Card><ErrorNote error={weeks.error} retry={() => weeks.refetch()} /></Card>
        ) : kind === "earnings" ? (
          <Earnings key={week?.first} week={week} />
        ) : (
          <Ipos key={week?.first} week={week} />
        )}
      </div>
      <ResearchFooter />
    </>
  );
}

/** "Tue Dec 8 – Mon Dec 14", plus which game week it is right now. */
function WeekLine({ week }: { week: GameWeek }) {
  const running = useRunningWeek().data;
  const current = useCurrentWeek().data;
  const span = { start_date: week.first, end_date: week.last };
  return (
    <div className="row-wrap" style={{ gap: 8 }}>
      <span className="meta">Game week {range(week.first, week.last)} (Tue to Mon)</span>
      {running && !running.ended && inWeek(running.week.start_date, span) && <Badge kind="info">Running now</Badge>}
      {current?.accepting_picks && inWeek(current.start_date, span) && <Badge kind="good">Picks open</Badge>}
    </div>
  );
}

const HOUR_TITLES: Record<string, string> = {
  bmo: "Before the open",
  dmh: "During the day",
  amc: "After the close",
};

function Earnings({ week }: { week: GameWeek | undefined }) {
  const q = useEarningsCalendar(week);
  if (q.isPending) return <Card label="Earnings"><SkeletonRows n={6} /></Card>;
  if (q.isError) return <Card label="Earnings"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const days = groupEarnings(q.data.events);
  if (days.length === 0)
    return (
      <Card label="Earnings" right={<Fresh f={q.data.freshness} />}>
        <Empty>No allowed stocks report earnings this week.</Empty>
      </Card>
    );
  return (
    <>
      <p className="meta" style={{ margin: 0 }}>
        {q.data.events.length} allowed {q.data.events.length === 1 ? "stock reports" : "stocks report"}. Open one
        to see its estimates and history.
      </p>
      {days.map((d, i) => (
        <Card
          flat
          key={d.date}
          label={day(d.date)}
          right={
            i === 0 && q.data.freshness.stale ? (
              <Fresh f={q.data.freshness} />
            ) : (
              <span className="meta">{d.count === 1 ? "1 report" : `${d.count} reports`}</span>
            )
          }
        >
          <div className="stack" style={{ gap: 16 }}>
            {d.hours.map((h) => (
              <div key={h.hour ?? "unknown"} className="stack" style={{ gap: 4 }}>
                <span className="meta strong">{h.hour ? HOUR_TITLES[h.hour] : "Time not given"}</span>
                <ShowMore items={h.events} n={8}>
                  {(e) => (
                    <Row
                      key={e.ticker}
                      href={`/research/${encodeURIComponent(e.ticker)}`}
                      lead={<Monogram ticker={e.ticker} />}
                      title={e.ticker}
                      meta={[
                        e.name,
                        e.revenue_estimate && `Revenue est. ${bigMoney(e.revenue_estimate)}`,
                      ]
                        .filter(Boolean)
                        .join(" · ") || undefined}
                      value={e.eps_estimate ? money(e.eps_estimate) : undefined}
                      sub={e.eps_estimate ? "EPS est." : undefined}
                    />
                  )}
                </ShowMore>
              </div>
            ))}
          </div>
        </Card>
      ))}
    </>
  );
}

const IPO_STATUS: Record<string, string> = {
  expected: "Expected",
  priced: "Priced",
  filed: "Filed",
  withdrawn: "Withdrawn",
};

function Ipos({ week }: { week: GameWeek | undefined }) {
  const q = useIpoCalendar(week);
  if (q.isPending) return <Card label="IPOs"><SkeletonRows n={5} /></Card>;
  if (q.isError) return <Card label="IPOs"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const ipos = q.data.ipos;
  return (
    <Card flat label="IPOs" right={<Fresh f={q.data.freshness} />}>
      {ipos.length === 0 ? (
        <Empty>No IPOs this week.</Empty>
      ) : (
        <ShowMore items={ipos} n={12}>
          {(i) => (
            <Row
              key={`${i.date}-${i.name}`}
              lead={<Monogram ticker={(i.ticker ?? i.name).toUpperCase()} />}
              title={i.name}
              meta={[i.ticker, i.exchange, day(i.date), i.shares ? `${compact(i.shares)} shares` : null]
                .filter(Boolean)
                .join(" · ")}
              value={i.price ? `$${i.price.replace("-", "–$")}` : undefined}
              sub={i.status ? (IPO_STATUS[i.status] ?? i.status) : undefined}
            />
          )}
        </ShowMore>
      )}
    </Card>
  );
}
