// The Kalshi page (context/KALSHI_PLAN.md K3): Jon's paper bets on NBA games, uploaded by his
// trader. Paper only: no real money. Nothing in the game reads any of this.
// Desktop: 7/5 broadsheet split (Tonight + past bets on the left, the record on the right).
// Phone: Tonight → the record → past bets.
import { useKalshiHistory, useKalshiRecord, useKalshiToday } from "../api/hooks";
import type { KalshiBet, KalshiLine, KalshiRecord } from "../api/types";
import { Badge, Button, Card, Empty, ErrorNote, Row, Rule, SkeletonRows } from "../components/ui";
import { day, money, when } from "../lib/format";
import {
  IMPORTED_NOTE,
  KALSHI_NAME,
  STRATEGY_LABEL,
  byGame,
  cents,
  chanceText,
  easternDay,
  lineMeta,
  pastDays,
  profitText,
  recordNotes,
  sideText,
  statusLabel,
  timingLabel,
  tonightOnly,
  wonLost,
} from "../lib/kalshi";

export default function Kalshi() {
  const today = useKalshiToday();
  const record = useKalshiRecord();
  const last = today.data?.last_bet_received_at ?? record.data?.last_bet_received_at ?? null;

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Jon's NBA model · paper bets, no real money</span>
          <h1 className="page-title">
            {KALSHI_NAME} <Badge kind="warn">Paper</Badge>
          </h1>
        </div>
        <span className="meta">
          {last ? <>Last bet received <span className="mono">{when(last)} ET</span></> : "No bets received yet"}
        </span>
      </div>

      <div className="kalshi-split">
        <div className="kalshi-tonight">
          <Card hero label={today.data ? `Tonight · ${day(today.data.day)}` : "Tonight"}>
            {today.isPending ? (
              <SkeletonRows />
            ) : today.isError ? (
              <ErrorNote error={today.error} retry={() => today.refetch()} />
            ) : (
              <Tonight bets={tonightOnly(today.data.bets, today.data.day)} />
            )}
          </Card>
        </div>

        <div className="kalshi-record">
          <Card label="Record" right={<Badge kind="warn">Paper</Badge>}>
            {record.isPending ? (
              <SkeletonRows n={3} />
            ) : record.isError ? (
              <ErrorNote error={record.error} retry={() => record.refetch()} />
            ) : (
              <RecordLines r={record.data} />
            )}
          </Card>
        </div>

        <div className="kalshi-past">
          <PastBets today={today.data?.day ?? easternDay(new Date().toISOString())} />
        </div>
      </div>
    </>
  );
}

function Tonight({ bets }: { bets: KalshiBet[] }) {
  if (bets.length === 0) return <Empty>No bets yet. They usually appear in the half hour before each game.</Empty>;
  return <Games bets={bets} />;
}

function Games({ bets }: { bets: KalshiBet[] }) {
  return (
    <div className="stack" style={{ gap: 16 }}>
      {byGame(bets).map((g) => (
        <div key={g.key}>
          <div className="kalshi-game">
            <span className="micro">{g.game}</span>
            <span className="meta mono">{when(g.starts_at)} ET</span>
          </div>
          <div className="list">
            {g.bets.map((b) => (
              <BetRow key={b.id} b={b} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function BetRow({ b }: { b: KalshiBet }) {
  const status = statusLabel(b);
  const timing = timingLabel(b);
  const profit = profitText(b);
  const n = Number(b.profit ?? 0);
  return (
    <Row
      lead={<span className={`kalshi-side mono ${b.side}`}>{sideText(b.side)}</span>}
      title={
        <>
          {b.bet}{" "}
          <span title={status.title}>
            <Badge kind={status.kind}>{status.text}</Badge>
          </span>
          {timing && (
            <span title={timing.title}>
              <Badge kind={timing.kind}>{timing.text}</Badge>
            </span>
          )}
        </>
      }
      meta={
        <>
          {STRATEGY_LABEL[b.strategy]} · {b.contracts} × {cents(b.price)} · model {chanceText(b.chance)} · received{" "}
          <span className="mono">{when(b.received_at)} ET</span>
        </>
      }
      value={
        profit === null ? (
          <span className="mono">{money(b.cost)}</span>
        ) : (
          <span className={`mono ${n > 0 ? "gain" : n < 0 ? "loss" : ""}`}>{profit}</span>
        )
      }
      sub={profit === null ? "cost" : `on ${money(b.cost)}`}
    />
  );
}

function LineRow({ tag, name, l }: { tag: string; name: string; l: KalshiLine }) {
  const n = Number(l.profit);
  return (
    <Row
      lead={<span className="kalshi-side mono" aria-hidden>{tag}</span>}
      title={name}
      meta={lineMeta(l)}
      value={
        <span className={`mono strong ${l.bets && n > 0 ? "gain" : l.bets && n < 0 ? "loss" : ""}`}>
          {l.bets ? money(l.profit, true) : "—"}
        </span>
      }
      sub={l.bets ? wonLost(l) : "no results yet"}
    />
  );
}

function RecordLines({ r }: { r: KalshiRecord }) {
  const imported = r.imported.bets + r.imported.pending > 0;
  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="list">
        <LineRow tag="ML" name="Game winners" l={r.moneyline} />
        <LineRow tag="PROP" name="Player props" l={r.props} />
        <LineRow tag="ALL" name="Together" l={r.total} />
      </div>
      {recordNotes(r).map((n) => (
        <p key={n} className="meta" style={{ margin: 0 }}>
          {n}
        </p>
      ))}
      {imported && (
        <>
          <Rule kind="dashed" />
          <div className="list">
            <LineRow tag="IMP" name="Imported" l={r.imported} />
          </div>
          <p className="meta" style={{ margin: 0 }}>
            {IMPORTED_NOTE}
          </p>
        </>
      )}
      <p className="meta" style={{ margin: 0 }}>
        Paper bets at the price on offer when the model picked, fees included. Results come from
        Kalshi.
      </p>
    </div>
  );
}

function PastBets({ today }: { today: string }) {
  const q = useKalshiHistory();
  const days = q.data ? pastDays(q.data.pages, today) : [];
  return (
    <Card flat label="Past bets">
      {q.isPending ? (
        <SkeletonRows />
      ) : q.isError ? (
        <ErrorNote error={q.error} retry={() => q.refetch()} />
      ) : days.length === 0 && !q.hasNextPage ? (
        <Empty>No past bets yet.</Empty>
      ) : (
        <div className="stack" style={{ gap: 20 }}>
          {days.length === 0 && <Empty>No bets in the last two weeks.</Empty>}
          {days.map((d) => (
            <div key={d.day}>
              <h3 className="micro kalshi-day">{day(d.day)}</h3>
              <Games bets={d.bets} />
            </div>
          ))}
          {q.hasNextPage && (
            <Button size="sm" onClick={() => q.fetchNextPage()} disabled={q.isFetchingNextPage}>
              {q.isFetchingNextPage ? "Loading…" : "Show older"}
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}
