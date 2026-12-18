// The Wildcard's page (context/WILDCARD_PLAN.md WC3; context/REDESIGN_PLAN.md §5E RD5).
// Desktop: 7/5 broadsheet split (Wildcard Points + Regular Points on left; Active Rule + Past Weeks on right).
// Phone: Active Rule on top → Wildcard Points → Regular Points → Past Weeks.
// Wildcard and Regular points are strictly separate and never added together (WC-D16).
import { useMemo, useState } from "react";
import { Link } from "react-router";

import { useCurrentWeek, useMe, useWeeks, useWildcardSeason } from "../api/hooks";
import type { WildcardSeason } from "../api/types";
import { StatusBadge, WildcardOpen } from "../components/WildcardParts";
import { Avatar, Badge, Card, Empty, ErrorNote, Row, SkeletonRows, Tabs } from "../components/ui";
import { range } from "../lib/format";
import { WILDCARD_NAME, seasonOf, signedPoints } from "../lib/wildcard";

const thisYear = () =>
  Number(new Intl.DateTimeFormat("en-US", { year: "numeric", timeZone: "America/New_York" }).format(new Date()));

export default function Wildcard() {
  const weeks = useWeeks();
  const current = useCurrentWeek();
  const me = useMe();
  const latest = useMemo(() => (weeks.data?.[0] ? seasonOf(weeks.data[0].month_key) : null), [weeks.data]);
  const [picked, setPicked] = useState<number | null>(null);
  const year = picked ?? latest ?? (weeks.isError ? thisYear() : null);
  const q = useWildcardSeason(year);
  const seasons = q.data?.seasons ?? [];

  const openWeek = current.data?.accepting_picks && current.data.wildcard.rule ? current.data : null;

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Optional side game · 0–5 pt wager</span>
          <h1 className="page-title">{WILDCARD_NAME}</h1>
        </div>
        {seasons.length > 1 && year !== null && (
          <Tabs
            segmented
            label="Season"
            value={String(year)}
            onChange={(v) => setPicked(Number(v))}
            options={[...seasons].reverse().map((y) => ({ value: String(y), label: String(y) }))}
          />
        )}
      </div>

      <div className="wildcard-split">
        {/* Active Rule Card: top on phone, top of right 5 cols on desktop */}
        <div className="wildcard-active">
          {openWeek && me.data ? (
            <Card
              hero
              label={`Active rule · ${range(openWeek.start_date, openWeek.end_date)}`}
              right={<StatusBadge status={openWeek.wildcard.status} />}
            >
              <WildcardOpen week={openWeek} me={me.data} />
            </Card>
          ) : (
            <Card label="Active rule">
              <Empty>No open Wildcard rule right now. A new rule is drawn each week when picks open.</Empty>
            </Card>
          )}
        </div>

        {/* Left 7 cols on desktop: Wildcard Points & Regular Points (strictly separate) */}
        <div className="wildcard-tables">
          {q.isPending ? (
            <Card flat label="Wildcard points"><SkeletonRows /></Card>
          ) : q.isError ? (
            <Card flat label="Wildcard points"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>
          ) : (
            <SeasonTables s={q.data} />
          )}
        </div>

        {/* Past Wildcard Weeks Archive: bottom of right 5 cols on desktop, bottom on phone */}
        <div className="wildcard-archive">
          {q.data && <PastWeeks s={q.data} />}
        </div>
      </div>
    </>
  );
}

function SeasonTables({ s }: { s: WildcardSeason }) {
  const me = useMe();
  const you = (id: number) => (id === me.data?.id ? "You · " : "");
  const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const anyWildcard = s.weeks.some((w) => w.rule !== null);

  return (
    <div className="stack" style={{ gap: 24 }}>
      <Card flat label={`Wildcard Points · ${s.year}`}>
        {!anyWildcard ? (
          <Empty>No finished Wildcard weeks in {s.year} yet.</Empty>
        ) : (
          <div className="list">
            {s.wildcard.map((r) => (
              <Row
                key={r.participant.id}
                lead={<><span className="rank mono">{r.rank}</span><Avatar p={r.participant} /></>}
                title={
                  <>
                    {r.participant.display_name}
                    {r.rank === 1 && r.points > 0 && <Badge kind="good">Leader</Badge>}
                  </>
                }
                meta={`${you(r.participant.id)}${r.entries} ${r.entries === 1 ? "entry" : "entries"} · ${plural(r.wins, "win")} · ${r.wagered} wagered`}
                value={
                  <span className={`mono strong ${r.points > 0 ? "gain" : r.points < 0 ? "loss" : ""}`}>
                    {signedPoints(r.points)}
                  </span>
                }
                sub="points"
              />
            ))}
          </div>
        )}
        <p className="meta" style={{ margin: "12px 0 0" }}>
          1st wins its wager, last loses it, middle gets 0. Standings don't change.{" "}
          <Link className="text-link" to="/rules">Rules →</Link>
        </p>
      </Card>

      <Card flat label={`Regular Points · ${s.year}`} right={<Badge kind="neutral">Separate</Badge>}>
        {s.regular.length === 0 || s.weeks.length === 0 ? (
          <Empty>No finished weeks in {s.year} yet.</Empty>
        ) : (
          <div className="list">
            {s.regular.map((r) => (
              <Row
                key={r.participant.id}
                lead={<><span className="rank mono">{r.rank}</span><Avatar p={r.participant} /></>}
                title={r.participant.display_name}
                meta={`${you(r.participant.id)}${plural(r.wins, "win")} in ${plural(r.weeks, "week")}`}
                value={<span className="mono strong">{r.points}</span>}
                sub="points"
              />
            ))}
          </div>
        )}
        <p className="meta" style={{ margin: "12px 0 0" }}>
          Tracked separately — never added to {WILDCARD_NAME} points. Regular picks scored +5 / +3 / +1 by weekly finish (missed 0).
        </p>
      </Card>
    </div>
  );
}

function PastWeeks({ s }: { s: WildcardSeason }) {
  return (
    <Card label={`Past Wildcard Weeks · ${s.year}`}>
      {s.weeks.length === 0 ? (
        <Empty>No finished weeks in {s.year} yet.</Empty>
      ) : (
        <div className="list">
          {[...s.weeks].reverse().map(({ week, rule, wildcard_status, players }) => {
            const entered = players.filter((p) => p.entered && p.wildcard_points !== null);
            const line = entered.length
              ? [...entered]
                  .sort((a, b) => (b.wildcard_points ?? 0) - (a.wildcard_points ?? 0) || a.participant.id - b.participant.id)
                  .map((p) => `${p.participant.display_name} ${signedPoints(p.wildcard_points)} (${p.wager}pt)`)
                  .join(" · ")
              : null;
            return (
              <Row
                key={week.id}
                href={`/history/${week.id}`}
                lead={<span className="rank mono">W{week.id}</span>}
                title={
                  <>
                    {range(week.start_date, week.end_date)}
                    {week.status === "void" && <Badge kind="neutral">Void</Badge>}
                    {wildcard_status === "scoring" && <Badge kind="warn">Awaiting prices</Badge>}
                  </>
                }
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
  );
}
