import { Link, useParams } from "react-router";

import { hasResults, useMe, useWeek, useWeekly } from "../api/hooks";
import { Avatar, Badge, Card, Empty, ErrorNote, Monogram, Return, Row, SkeletonRows } from "../components/ui";
import { LostBadge, WheelRow, vsWords } from "../components/WheelParts";
import { StatusBadge, WildcardPickRows, WildcardPlaceRows } from "../components/WildcardParts";
import { price, range, when, whenLong } from "../lib/format";
import { WHEEL_NAME, WHEEL_REF } from "../lib/wheel";
import { WILDCARD_NAME } from "../lib/wildcard";

export default function WeekDetail() {
  const id = Number(useParams().weekId);
  const week = useWeek(id);
  const done = week.data ? hasResults(week.data) : false;
  const results = useWeekly(done ? id : null);
  const open = week.data?.accepting_picks ?? false;
  const me = useMe();

  return (
    <>
      <div className="page-head">
        <div className="stack">
          <Link to="/history" className="meta">← History</Link>
          <h1 className="page-title">{week.data ? `Week of ${range(week.data.start_date, week.data.end_date)}` : "Week"}</h1>
        </div>
      </div>
      <div className="grid">
        <Card
          label={done ? "Results" : "Picks"}
          right={results.data?.void ? <Badge kind="neutral">Void</Badge> : week.data && !done ? <span className="meta">{open ? "Locks" : "Locked"} {whenLong(week.data.lock_at)}</span> : null}
        >
          {week.isPending || (done && results.isPending) ? <SkeletonRows /> : week.isError ? <ErrorNote error={week.error} retry={() => week.refetch()} /> : results.isError ? (
            <ErrorNote error={results.error} retry={() => results.refetch()} />
          ) : results.data ? (
            <div className="list">
              {results.data.results.map((r) => (
                <Row
                  key={r.participant.id}
                  href={r.ticker ? `/research/${encodeURIComponent(r.ticker)}` : undefined}
                  lead={r.ticker ? <Monogram ticker={r.ticker} /> : <Avatar p={r.participant} />}
                  title={<>{r.ticker ?? r.participant.display_name}{r.ticker && <span className="meta" style={{ fontWeight: 400 }}>{r.participant.display_name}</span>}{r.is_winner && <Badge kind="good">Winner</Badge>}{r.missed && <Badge kind="warn">Missing</Badge>}<LostBadge v={r.vs_wheel} /></>}
                  meta={[
                    r.missed ? `Missed: counted as the week's worst return${r.credited_from ? ` ($1 credited in ${r.credited_from.display_name}'s pick)` : ""}` : `${price(r.start_price)} open → ${price(r.end_price)} close`,
                    vsWords(r.vs_wheel),
                  ].filter(Boolean).join(" · ")}
                  value={<Return v={r.effective_return_pct} strong />}
                />
              ))}
            </div>
          ) : week.data.picks.length === 0 && open ? (
            <Empty>No picks yet. Picks lock {whenLong(week.data.lock_at)}.</Empty>
          ) : (
            <div className="list">
              {week.data.picks.map((p) => (
                <Row key={p.participant.id} href={`/research/${encodeURIComponent(p.ticker)}`} lead={<Avatar p={p.participant} />} title={p.participant.display_name} meta={open ? `Changed ${when(p.updated_at)}` : "Results after the week ends"} value={p.ticker} />
              ))}
              {week.data.missing.map((p) => (
                <Row key={p.id} lead={<Avatar p={p} />} title={p.display_name} meta={open ? undefined : "Missed: counts as the week's worst return"} value={open ? <Badge kind="neutral">No pick yet</Badge> : <Badge kind="warn">Missing</Badge>} />
              ))}
            </div>
          )}
          {done && results.data && !results.data.void && (
            <p className="meta" style={{ margin: "12px 0 0" }}>Returns are split-adjusted, from the first day's open to the last day's close; dividends are ignored.</p>
          )}
        </Card>
        {week.data && (
          <Card label={WHEEL_NAME}>
            <div className="list">
              <WheelRow w={results.data?.wheel ?? week.data.wheel} />
            </div>
            <p className="meta" style={{ margin: "12px 0 0" }}>
              A random stock nobody picked, drawn when picks lock. A benchmark: it never wins a week{done && !results.data?.void ? `; each of you beat it, lost to it or tied it by return` : ""}.
              {results.data?.void ? ` Nobody picked, so nobody has a result against ${WHEEL_REF}.` : ""}
            </p>
          </Card>
        )}
        {week.data?.wildcard.rule && (
          <Card label={`${WILDCARD_NAME} · ${week.data.wildcard.rule.label}`} right={<StatusBadge status={week.data.wildcard.status} />}>
            {week.data.wildcard.picks.length === 0 ? (
              <Empty>{open ? "No Wildcard picks yet." : "Nobody entered the Wildcard this week."}</Empty>
            ) : week.data.wildcard.status === "open" ? (
              <WildcardPickRows picks={week.data.wildcard.picks} meId={me.data?.id} />
            ) : (
              <WildcardPlaceRows picks={week.data.wildcard.picks} scored={week.data.wildcard.status === "scored"} meId={me.data?.id} />
            )}
            <p className="meta" style={{ margin: "12px 0 0" }}>
              {week.data.wildcard.status === "scored"
                ? "Places by return among entrants: 1st won its wager, last lost it, anyone between 0. Ties share the higher place."
                : week.data.wildcard.status === "scoring"
                  ? "Points once every entered stock has its prices."
                  : "Places and points after the week ends. A side game: the results above don't change."}{" "}
              <Link className="text-link" to="/wildcard">Season table</Link>
            </p>
          </Card>
        )}
      </div>
    </>
  );
}
