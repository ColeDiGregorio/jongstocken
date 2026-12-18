// The Wildcard's page (context/WILDCARD_PLAN.md WC3): the season's Wildcard points first,
// Regular points below, a season switcher, and each week's rule and points. Every number is
// from the API; Wildcard and Regular points are never added together.
import { useMemo, useState } from "react";
import { Link } from "react-router";

import { useMe, useWeeks, useWildcardSeason } from "../api/hooks";
import type { WildcardSeason } from "../api/types";
import { Avatar, Badge, Card, Empty, ErrorNote, Row, SkeletonRows, Tabs } from "../components/ui";
import { range } from "../lib/format";
import { WILDCARD_NAME, seasonOf, signedPoints } from "../lib/wildcard";

const thisYear = () => Number(new Intl.DateTimeFormat("en-US", { year: "numeric", timeZone: "America/New_York" }).format(new Date()));

export default function Wildcard() {
  const weeks = useWeeks();
  const latest = useMemo(() => (weeks.data?.[0] ? seasonOf(weeks.data[0].month_key) : null), [weeks.data]);
  const [picked, setPicked] = useState<number | null>(null);
  const year = picked ?? latest ?? (weeks.isError ? thisYear() : null);
  const q = useWildcardSeason(year);
  const seasons = q.data?.seasons ?? [];

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <h1 className="page-title">{WILDCARD_NAME}</h1>
        {seasons.length > 1 && year !== null && (
          <Tabs
            label="Season"
            value={String(year)}
            onChange={(v) => setPicked(Number(v))}
            options={[...seasons].reverse().map((y) => ({ value: String(y), label: String(y) }))}
          />
        )}
      </div>
      {q.isPending ? (
        <Card label="Wildcard points"><SkeletonRows /></Card>
      ) : q.isError ? (
        <Card label="Wildcard points"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>
      ) : (
        <Season s={q.data} />
      )}
    </>
  );
}

function Season({ s }: { s: WildcardSeason }) {
  const me = useMe();
  const you = (id: number) => (id === me.data?.id ? "You · " : "");
  const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const anyWildcard = s.weeks.some((w) => w.rule !== null);
  return (
    <div className="grid">
      <Card label={`Wildcard points · ${s.year}`}>
        {!anyWildcard ? (
          <Empty>No finished Wildcard weeks in {s.year} yet. Each week's rule is drawn when picks open; enter it on This week.</Empty>
        ) : (
          <div className="list">
            {s.wildcard.map((r) => (
              <Row
                key={r.participant.id}
                lead={<><span className="rank">{r.rank}</span><Avatar p={r.participant} /></>}
                title={<>{r.participant.display_name}{r.rank === 1 && r.points > 0 && <Badge kind="good">Leader</Badge>}</>}
                meta={`${you(r.participant.id)}${r.entries} ${r.entries === 1 ? "entry" : "entries"} · ${plural(r.wins, "win")} · ${r.wagered} wagered`}
                value={<span className={r.points > 0 ? "gain" : r.points < 0 ? "loss" : undefined}>{signedPoints(r.points)}</span>}
                sub="points"
              />
            ))}
          </div>
        )}
        <p className="meta" style={{ margin: "12px 0 0" }}>
          1st wins its wager, last loses it, anyone between gets 0. A side game: Standings don't change. <Link className="text-link" to="/rules">Rules</Link>
        </p>
      </Card>

      <Card label={`Regular points · ${s.year}`}>
        {s.regular.length === 0 || s.weeks.length === 0 ? (
          <Empty>No finished weeks in {s.year} yet.</Empty>
        ) : (
          <div className="list">
            {s.regular.map((r) => (
              <Row
                key={r.participant.id}
                lead={<><span className="rank">{r.rank}</span><Avatar p={r.participant} /></>}
                title={r.participant.display_name}
                meta={`${you(r.participant.id)}${plural(r.wins, "win")} in ${plural(r.weeks, "week")}`}
                value={String(r.points)}
                sub="points"
              />
            ))}
          </div>
        )}
        <p className="meta" style={{ margin: "12px 0 0" }}>
          Your regular picks as points: +5, +3 and +1 by your place each week, a missed pick 0. For comparison only: never added to {WILDCARD_NAME} points, and Standings rank by sum of %, wins and picks value as always.
        </p>
      </Card>

      <Card label={`Weeks · ${s.year}`}>
        {s.weeks.length === 0 ? (
          <Empty>No finished weeks in {s.year} yet.</Empty>
        ) : (
          <div className="list">
            {[...s.weeks].reverse().map(({ week, rule, wildcard_status, players }) => {
              const entered = players.filter((p) => p.entered && p.wildcard_points !== null);
              const line = entered.length
                ? [...entered]
                    .sort((a, b) => (b.wildcard_points ?? 0) - (a.wildcard_points ?? 0) || a.participant.id - b.participant.id)
                    .map((p) => `${p.participant.display_name} ${signedPoints(p.wildcard_points)} (wager ${p.wager})`)
                    .join(" · ")
                : null;
              return (
                <Row
                  key={week.id}
                  href={`/history/${week.id}`}
                  lead={<span className="rank">{week.id}</span>}
                  title={<>{range(week.start_date, week.end_date)}{week.status === "void" && <Badge kind="neutral">Void</Badge>}{wildcard_status === "scoring" && <Badge kind="warn">Awaiting prices</Badge>}</>}
                  meta={
                    rule === null
                      ? "No Wildcard this week"
                      : [rule, wildcard_status === "scored" ? line ?? "Nobody entered" : null].filter(Boolean).join(" · ")
                  }
                />
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
