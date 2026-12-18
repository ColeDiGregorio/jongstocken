import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useSearchParams } from "react-router";

import { ApiError, api } from "../api/client";
import { useMe, useParticipants, usePortfolio, usePortfolios, useWeeks, useWheelPortfolio } from "../api/hooks";
import type { Participant, Portfolio, Position, Rollover, WeekSummary } from "../api/types";
import { WheelTick } from "../components/WheelParts";
import { Badge, Card, CountUp, Empty, ErrorNote, Modal, Monogram, Return, Row, Skeleton, SkeletonRows, Tabs, useToast } from "../components/ui";
import { day, errorMessage, money, price, range } from "../lib/format";
import { playerColor } from "../lib/players";
import { stockHref } from "../lib/research";
import { WHEEL_NAME } from "../lib/wheel";

type Who = string; // participant id as a string, or "shared"

const ratio = (gain: string, cost: string) => (Number(cost) ? Number(gain) / Number(cost) : 0);

export default function Portfolios() {
  const me = useMe();
  const people = useParticipants();
  // ?show=shared opens Shared first. Retired ?show=wheel redirects to /.
  const [params] = useSearchParams();
  const [who, setWho] = useState<Who | null>(() => (params.get("show") === "shared" ? "shared" : null));
  useEffect(() => {
    if (who === null && me.data) setWho(String(me.data.id));
  }, [me.data, who]);

  if (params.get("show") === "wheel") return <Navigate to="/" replace />;
  const ordered = [...(people.data ?? [])].sort((a, b) => (a.id === me.data?.id ? -1 : b.id === me.data?.id ? 1 : a.id - b.id));
  const sel = who ?? (me.data ? String(me.data.id) : null);
  const target = sel === null ? null : sel === "shared" ? "shared" : Number(sel);

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">$1 per pick · held forever</span>
          <h1 className="page-title">Portfolios</h1>
        </div>
        {sel && (
          <Tabs
            segmented
            label="Portfolio"
            value={sel}
            onChange={setWho}
            options={[
              ...ordered.map((p) => ({
                value: String(p.id),
                label: p.id === me.data?.id ? `${p.display_name} (You)` : p.display_name,
              })),
              { value: "shared", label: "Shared" },
            ]}
          />
        )}
      </div>
      {target === null ? (
        me.isError ? <Card><ErrorNote error={me.error} retry={() => me.refetch()} /></Card> : <Card><Skeleton h={80} /></Card>
      ) : (
        <PortfolioView who={target} me={me.data ?? null} people={ordered} />
      )}
    </>
  );
}

function PortfolioView({ who, me, people }: { who: number | "shared"; me: Participant | null; people: Participant[] }) {
  const q = usePortfolio(who);
  const weeks = useWeeks();
  const weekById = new Map((weeks.data ?? []).map((w) => [w.id, w]));
  if (q.isPending) {
    return (
      <div className="broadsheet-8-4">
        <div className="broadsheet-main">
          <Card hero label="Value"><Skeleton h={56} w="60%" /></Card>
          <Card flat label="Holdings"><SkeletonRows /></Card>
        </div>
        <aside className="broadsheet-rail"><Card label="Players compared"><SkeletonRows /></Card></aside>
      </div>
    );
  }
  if (q.isError) return <Card label="Value"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const p = q.data;
  const shared = who === "shared";
  const count = p.positions.length + p.not_yet_priced.length;

  return (
    <div className="broadsheet-8-4">
      <div className="broadsheet-main">
        <HeroLedger p={p} label={shared ? "Shared portfolio" : `${p.participant?.display_name ?? ""}'s portfolio`} />

        <Card flat label="Holdings" right={<span className="meta mono">{count} position{count === 1 ? "" : "s"}</span>}>
          {p.positions.length === 0 && p.not_yet_priced.length === 0 ? (
            <Empty>No stocks yet. Every pick becomes a position once its week starts.</Empty>
          ) : (
            <div className="list">
              {[...p.positions].reverse().map((pos) => (
                <Holding
                  key={`${pos.week_id}-${pos.participant.id}`}
                  pos={pos}
                  week={weekById.get(pos.week_id)}
                  shared={shared}
                  mine={me?.id === pos.participant.id}
                />
              ))}
              {p.not_yet_priced.map((n) => (
                <Row
                  key={`p-${n.week_id}-${n.participant.id}`}
                  href={stockHref(n.ticker)}
                  lead={<Monogram ticker={n.ticker} />}
                  title={<>{n.ticker}<Badge kind="warn">Awaiting prices</Badge></>}
                  meta={`${shared ? `${n.participant.display_name} · ` : ""}Bought at the open ${day(n.bought_on)} · priced after the close`}
                />
              ))}
            </div>
          )}
        </Card>
      </div>

      <aside className="broadsheet-rail" aria-label="Players compared">
        {!shared ? (
          <Compared people={people} />
        ) : (
          <Card label="How shared works">
            <p className="meta" style={{ margin: 0 }}>
              The real holdings: $1 from each of you ($3 total) in every stock anyone picked, held forever.
            </p>
          </Card>
        )}
      </aside>
    </div>
  );
}

type Totals = Pick<Portfolio, "dollars_in" | "value" | "gain" | "cash" | "valued_as_of"> & { not_yet_priced: unknown[] };

/** 3-column ruled Hero Ledger Strip (Current Value | Dollars Put In | Total Return). */
function HeroLedger({ p, label }: { p: Totals; label: string }) {
  if (Number(p.dollars_in) === 0) {
    const waiting = p.not_yet_priced.length > 0;
    return (
      <Card hero label={label}>
        <div className="stack" style={{ gap: 6 }}>
          <span className="hero-num" style={{ fontSize: 22 }}>{waiting ? "Not priced yet" : "Nothing invested yet"}</span>
          <span className="meta">
            {waiting
              ? "The first stocks were bought at the open. Values show after the close (about 6 PM ET)."
              : "Every pick puts $1 into its stock at the open on the first day of its week."}
          </span>
        </div>
      </Card>
    );
  }
  const ret = ratio(p.gain, p.dollars_in);
  return (
    <Card
      hero
      label={label}
      right={
        <span className="meta">
          {p.valued_as_of ? `Close ${day(p.valued_as_of)}` : "Awaiting first close"}
        </span>
      }
    >
      <div className="ledger-strip">
        <div className="ledger-cell">
          <span className="micro">Current Value</span>
          <span className="hero-num"><CountUp value={p.value} format={money} /></span>
        </div>
        <div className="ledger-cell">
          <span className="micro">Dollars Put In</span>
          <span className="ledger-figure mono">{money(p.dollars_in)}</span>
          {Number(p.cash) > 0 && <span className="meta mono">{money(p.cash)} in cash</span>}
        </div>
        <div className="ledger-cell">
          <span className="micro">Total Return</span>
          <span className="ledger-figure"><Return v={ret} strong animate /></span>
          <span className="meta mono">{money(p.gain, true)}</span>
        </div>
      </div>
    </Card>
  );
}

function Holding({ pos, week, shared, mine }: { pos: Position; week: WeekSummary | undefined; shared: boolean; mine: boolean }) {
  const [rolling, setRolling] = useState(false);
  const renamed = pos.rollovers.length === 0 && pos.holding.ticker !== pos.picked_ticker;
  const badge =
    pos.status === "cash" ? (
      <Badge kind="warn">FROZEN · CASH</Badge>
    ) : pos.status === "rolling" ? (
      <Badge kind="info">Rolling</Badge>
    ) : null;
  const meta = [
    shared ? pos.participant.display_name : null,
    week ? `Wk ${week.id} · ${range(week.start_date, week.end_date)}` : null,
    renamed ? `was ${pos.picked_ticker}` : pos.rollovers.length ? `from ${pos.picked_ticker}` : null,
    pos.status === "cash" ? `stopped ${pos.holding.last_trade_date ? day(pos.holding.last_trade_date) : ""}, held as cash` : null,
    pos.status === "rolling" && pos.rolling_into ? `into ${pos.rolling_into.ticker} at open ${day(pos.rolling_into.bought_on)}` : null,
    pos.status === "held" && pos.holding.buy_price ? `bought ${price(pos.holding.buy_price)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <>
      <Row
        href={pos.status === "cash" ? undefined : stockHref(pos.holding.ticker)}
        lead={<Monogram ticker={pos.holding.ticker} />}
        title={
          <>
            <span className="mono strong">{pos.holding.ticker}</span>
            {badge}
            {pos.status === "cash" && mine && !shared && (
              <button type="button" className="btn primary small" onClick={() => setRolling(true)}>
                Roll over
              </button>
            )}
          </>
        }
        meta={meta}
        value={money(pos.value)}
        sub={<Return v={ratio(pos.gain, pos.cost)} />}
      />
      {rolling && <RollModal pos={pos} onClose={() => setRolling(false)} />}
    </>
  );
}

function RollModal({ pos, onClose }: { pos: Position; onClose: () => void }) {
  const [ticker, setTicker] = useState("");
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const roll = useMutation({
    mutationFn: () =>
      api<Rollover>(`/portfolios/${pos.participant.id}/rollovers`, {
        method: "POST",
        body: JSON.stringify({ week_id: pos.week_id, ticker: ticker.trim() }),
      }),
    onSuccess: (r) => {
      toast(`Rolling into ${r.ticker} at the open ${day(r.rolled_on)}`);
      qc.invalidateQueries({ queryKey: ["portfolio"] });
      onClose();
    },
    onError: (err) => setError(errorMessage(err instanceof ApiError ? err.code : undefined)),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ticker.trim()) roll.mutate();
  };
  return (
    <Modal title={`Roll over ${pos.holding.ticker}`} onClose={onClose}>
      <p className="meta" style={{ margin: 0 }}>
        {money(pos.value)} in cash goes into the new stock at the next market open.
      </p>
      <form className="stack" style={{ gap: 12 }} onSubmit={submit}>
        <div className="field">
          <label className="sr-only" htmlFor="roll-ticker">New ticker</label>
          <input
            id="roll-ticker"
            className="input"
            placeholder="New ticker"
            value={ticker}
            autoComplete="off"
            spellCheck={false}
            onChange={(e) => { setTicker(e.target.value.toUpperCase()); setError(null); }}
          />
          <span className={`hint ${error ? "bad" : ""}`}>{error ?? "Any allowed US common stock."}</span>
        </div>
        <div className="row-wrap" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn primary" disabled={!ticker.trim() || roll.isPending}>
            {roll.isPending ? "Saving…" : "Confirm"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

/** Players compared: horizontal comparison bars + read-only Wheel $1/spin reference line. */
function Compared({ people }: { people: Participant[] }) {
  const qs = usePortfolios(people.map((p) => p.id));
  const wheel = useWheelPortfolio();
  const data = qs
    .map((q) => q.data)
    .filter((d): d is Portfolio => Boolean(d?.participant) && Number(d!.dollars_in) > 0)
    .sort((a, b) => Number(b.value) - Number(a.value));

  const wheelData = wheel.data && Number(wheel.data.dollars_in) > 0 ? wheel.data : null;
  const maxVal = Math.max(
    1,
    ...data.map((d) => Number(d.value)),
    wheelData ? Number(wheelData.value) : 0,
  );

  return (
    <Card label="Players compared">
      {qs.some((q) => q.isPending) ? (
        <SkeletonRows />
      ) : data.length === 0 ? (
        <Empty>Nothing to compare until the first picks are priced.</Empty>
      ) : (
        <div className="compare-list">
          {data.map((d) => {
            const pctWidth = Math.max(4, (Number(d.value) / maxVal) * 100);
            const id = d.participant!.id;
            return (
              <div className="compare-row" key={id}>
                <div className="compare-top">
                  <span className="compare-who">
                    <i className="dot" style={{ background: playerColor(id) }} aria-hidden />
                    <span className="strong">{d.participant!.display_name}</span>
                    <span className="meta mono">{money(d.dollars_in)} in</span>
                  </span>
                  <span className="compare-val">
                    <span className="mono strong">{money(d.value)}</span>{" "}
                    <Return v={ratio(d.gain, d.dollars_in)} />
                  </span>
                </div>
                <div className="compare-track" aria-hidden>
                  <div
                    className="compare-fill"
                    style={{ width: `${pctWidth}%`, background: playerColor(id) }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}

      {wheelData && (
        <div className="wheel-bench" style={{ marginTop: 14 }}>
          <div className="wheel-bench-main">
            <WheelTick />
            <span className="meta strong" style={{ color: "var(--text)" }}>{WHEEL_NAME}</span>
            <span className="meta mono">· $1/spin ({money(wheelData.dollars_in)} in)</span>
          </div>
          <div className="wheel-bench-val">
            <span className="mono strong">{money(wheelData.value)}</span>{" "}
            <Return v={ratio(wheelData.gain, wheelData.dollars_in)} />
          </div>
        </div>
      )}
    </Card>
  );
}
