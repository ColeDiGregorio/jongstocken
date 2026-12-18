import { Link, useParams } from "react-router";

import { hasResults, useMe, useWeek, useWeekly } from "../api/hooks";
import { LostBadge, WheelRow, vsWords } from "../components/WheelParts";
import { StatusBadge, WildcardPickRows, WildcardPlaceRows } from "../components/WildcardParts";
import { Avatar, Badge, Card, Empty, ErrorNote, Monogram, Return, Row, Rule, SkeletonRows } from "../components/ui";
import { price, range, when, whenLong } from "../lib/format";
import { WHEEL_NAME, WHEEL_REF } from "../lib/wheel";
import { WILDCARD_NAME } from "../lib/wildcard";
import { HistoryMasterDetail } from "./History";

/** Inline Week Detail panel: used both in Desktop History's right pane and on Phone /history/:weekId. */
export function WeekDetailPanel({ id }: { id: number }) {
  const week = useWeek(id);
  const done = week.data ? hasResults(week.data) : false;
  const results = useWeekly(done ? id : null);
  const open = week.data?.accepting_picks ?? false;
  const me = useMe();

  return (
    <div className="stack" style={{ gap: 16 }}>
      <Card
        hero
        label={week.data ? `Week ${week.data.id} · ${range(week.data.start_date, week.data.end_date)}` : `Week ${id}`}
        right={
          results.data?.void ? (
            <Badge kind="neutral">Void</Badge>
          ) : week.data && !done ? (
            <span className="meta mono">{open ? "Locks" : "Locked"} {whenLong(week.data.lock_at)}</span>
          ) : (
            <Badge kind="info">Final box score</Badge>
          )
        }
      >
        {week.isPending || (done && results.isPending) ? (
          <SkeletonRows />
        ) : week.isError ? (
          <ErrorNote error={week.error} retry={() => week.refetch()} />
        ) : results.isError ? (
          <ErrorNote error={results.error} retry={() => results.refetch()} />
        ) : results.data ? (
          <div className="list">
            {results.data.results.map((r) => (
              <Row
                key={r.participant.id}
                href={r.ticker ? `/research/${encodeURIComponent(r.ticker)}` : undefined}
                lead={r.ticker ? <Monogram ticker={r.ticker} /> : <Avatar p={r.participant} />}
                title={
                  <>
                    <span className={r.ticker ? "mono strong" : "strong"}>{r.ticker ?? r.participant.display_name}</span>
                    {r.ticker && <span className="meta" style={{ fontWeight: 400 }}>{r.participant.display_name}</span>}
                    {r.is_winner && <Badge kind="good">Winner</Badge>}
                    {r.missed && <Badge kind="urgent">Missing</Badge>}
                    <LostBadge v={r.vs_wheel} />
                  </>
                }
                meta={[
                  r.missed
                    ? `Missed: counted as the week's worst return${r.credited_from ? ` ($1 credited in ${r.credited_from.display_name}'s pick)` : ""}`
                    : `${price(r.start_price)} open → ${price(r.end_price)} close`,
                  vsWords(r.vs_wheel),
                ]
                  .filter(Boolean)
                  .join(" · ")}
                value={<Return v={r.effective_return_pct} strong />}
              />
            ))}
          </div>
        ) : week.data.picks.length === 0 && open ? (
          <Empty>No picks yet. Picks lock {whenLong(week.data.lock_at)}.</Empty>
        ) : (
          <div className="list">
            {week.data.picks.map((p) => (
              <Row
                key={p.participant.id}
                href={`/research/${encodeURIComponent(p.ticker)}`}
                lead={<Avatar p={p.participant} />}
                title={p.participant.display_name}
                meta={open ? `Changed ${when(p.updated_at)}` : "Results after the week ends"}
                value={p.ticker}
              />
            ))}
            {week.data.missing.map((p) => (
              <Row
                key={p.id}
                lead={<Avatar p={p} />}
                title={p.display_name}
                meta={open ? undefined : "Missed: counts as the week's worst return"}
                value={open ? <Badge kind="neutral">No pick yet</Badge> : <Badge kind="urgent">Missing</Badge>}
              />
            ))}
          </div>
        )}

        {done && results.data && !results.data.void && (
          <p className="meta" style={{ margin: "12px 0 0" }}>
            Returns are split-adjusted, from the first day's open to the last day's close; dividends are ignored.
          </p>
        )}

        {week.data && (
          <>
            <Rule kind="dashed" />
            <div className="stack" style={{ gap: 4 }}>
              <span className="micro">{WHEEL_NAME} benchmark</span>
              <WheelRow w={results.data?.wheel ?? week.data.wheel} />
              <p className="meta" style={{ margin: 0 }}>
                Random stock drawn when picks lock — benchmark only, never wins a week.
                {results.data?.void ? ` Nobody picked, so nobody has a result against ${WHEEL_REF}.` : ""}
              </p>
            </div>
          </>
        )}
      </Card>

      {week.data?.wildcard.rule && (
        <Card
          label={`${WILDCARD_NAME} · “${week.data.wildcard.rule.label}”`}
          right={<StatusBadge status={week.data.wildcard.status} />}
        >
          {week.data.wildcard.picks.length === 0 ? (
            <Empty>{open ? "No Wildcard picks yet." : "Nobody entered the Wildcard this week."}</Empty>
          ) : week.data.wildcard.status === "open" ? (
            <WildcardPickRows picks={week.data.wildcard.picks} meId={me.data?.id} />
          ) : (
            <WildcardPlaceRows
              picks={week.data.wildcard.picks}
              scored={week.data.wildcard.status === "scored"}
              meId={me.data?.id}
            />
          )}
          <p className="meta" style={{ margin: "12px 0 0" }}>
            {week.data.wildcard.status === "scored"
              ? "Places by return among entrants: 1st won its wager, last lost it, anyone between 0. Ties share the higher place."
              : week.data.wildcard.status === "scoring"
                ? "Points once every entered stock has its prices."
                : "Places and points after the week ends. A side game: the results above don't change."}{" "}
            <Link className="text-link" to="/wildcard">Season table →</Link>
          </p>
        </Card>
      )}
    </div>
  );
}

export default function WeekDetail() {
  const id = Number(useParams().weekId);
  return <HistoryMasterDetail selectedWeekId={Number.isFinite(id) ? id : null} drillDown />;
}
