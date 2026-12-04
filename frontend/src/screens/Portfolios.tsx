import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";

import { ApiError, api } from "../api/client";
import { useMe, useParticipants, usePortfolio, usePortfolios, useWheelPortfolio, useWeeks } from "../api/hooks";
import type { Participant, Portfolio, Position, Rollover, WeekSummary, WheelHolding } from "../api/types";
import { WheelAvatar } from "../components/WheelParts";
import { Avatar, Badge, Card, CountUp, Empty, ErrorNote, Modal, Monogram, Return, Row, Skeleton, SkeletonRows, Tabs, useToast } from "../components/ui";
import { day, errorMessage, money, price, range } from "../lib/format";
import { stockHref } from "../lib/research";
import { WHEEL_NAME, WHEEL_REF } from "../lib/wheel";

type Who = string; // participant id as a string, "shared" or "wheel"

const ratio = (gain: string, cost: string) => (Number(cost) ? Number(gain) / Number(cost) : 0);

export default function Portfolios() {
  const me = useMe();
  const people = useParticipants();
  // ?show=wheel or ?show=shared opens that portfolio first (a link from elsewhere).
  const [params] = useSearchParams();
  const [who, setWho] = useState<Who | null>(() => {
    const show = params.get("show");
    return show === "wheel" || show === "shared" ? show : null;
  });
  useEffect(() => {
    if (who === null && me.data) setWho(String(me.data.id));
  }, [me.data, who]);

  const ordered = [...(people.data ?? [])].sort((a, b) => (a.id === me.data?.id ? -1 : b.id === me.data?.id ? 1 : a.id - b.id));
  const sel = who ?? (me.data ? String(me.data.id) : null);
  const target = sel === null || sel === "wheel" ? null : sel === "shared" ? "shared" : Number(sel);

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <h1 className="page-title">Portfolios</h1>
        {sel && (
          <Tabs
            label="Portfolio"
            value={sel}
            onChange={setWho}
            options={[
              ...ordered.map((p) => ({ value: String(p.id), label: p.display_name })),
              { value: "shared", label: "Shared" },
              { value: "wheel", label: WHEEL_NAME },
            ]}
          />
        )}
      </div>
      {sel === "wheel" ? (
        <WheelPortfolioView />
      ) : target === null ? (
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
  if (q.isPending) return <div className="grid"><Card hero label="Value"><Skeleton h={40} w="35%" /></Card><Card label="Holdings"><SkeletonRows /></Card></div>;
  if (q.isError) return <Card label="Value"><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const p = q.data;
  const shared = who === "shared";
  const count = p.positions.length + p.not_yet_priced.length;
  return (
    <div className="grid">
      <div className="grid split">
        <Hero p={p} label={shared ? "Shared portfolio" : `${p.participant?.display_name ?? ""}'s portfolio`} />
        {!shared ? <Compared people={people} /> : <Card label="How it works"><p className="meta" style={{ margin: 0 }}>The real holdings: $1 from each of you (so $3) in every stock anyone picked, held forever.</p></Card>}
      </div>
      <Card label="Holdings" right={<span className="meta">{count} position{count === 1 ? "" : "s"}</span>}>
        {p.positions.length === 0 && p.not_yet_priced.length === 0 ? (
          <Empty>No stocks yet. Every pick becomes a position once its week starts.</Empty>
        ) : (
          <div className="list">
            {[...p.positions].reverse().map((pos) => (
              <Holding key={`${pos.week_id}-${pos.participant.id}`} pos={pos} week={weekById.get(pos.week_id)} shared={shared} mine={me?.id === pos.participant.id} />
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
  );
}

type Totals = Pick<Portfolio, "dollars_in" | "value" | "gain" | "cash" | "valued_as_of"> & { not_yet_priced: unknown[] };

function Hero({ p, label, idle = "Every pick puts $1 into its stock at the open on the first day of its week." }: {
  p: Totals;
  label: string;
  idle?: string; // what "nothing invested yet" means here
}) {
  if (Number(p.dollars_in) === 0) {
    const waiting = p.not_yet_priced.length > 0;
    return (
      <Card hero label={label}>
        <div className="stack" style={{ gap: 8 }}>
          <span className="hero-num" style={{ fontSize: 24 }}>{waiting ? "Not priced yet" : "Nothing invested yet"}</span>
          <span className="meta">
            {waiting
              ? "The first stocks were bought at the open. Values show after the close (about 6 PM ET)."
              : idle}
          </span>
        </div>
      </Card>
    );
  }
  return (
    <Card hero label={label}>
      <div className="stack" style={{ gap: 8 }}>
        <span className="hero-num"><CountUp value={p.value} format={money} /></span>
        <div className="row-wrap">
          <Return v={ratio(p.gain, p.dollars_in)} strong animate />
          <span className="meta">{money(p.gain, true)} on {money(p.dollars_in)} put in</span>
        </div>
        <span className="meta">
          {Number(p.cash) > 0 ? `${money(p.cash)} in cash · ` : ""}
          {p.valued_as_of ? `Valued at the close ${day(p.valued_as_of)}` : "Values start after the first close"}
        </span>
      </div>
    </Card>
  );
}

function Holding({ pos, week, shared, mine }: { pos: Position; week: WeekSummary | undefined; shared: boolean; mine: boolean }) {
  const [rolling, setRolling] = useState(false);
  const renamed = pos.rollovers.length === 0 && pos.holding.ticker !== pos.picked_ticker;
  const badge =
    pos.status === "cash" ? <Badge kind="warn">Frozen</Badge> : pos.status === "rolling" ? <Badge kind="info">Rolling</Badge> : null;
  const meta = [
    shared ? pos.participant.display_name : null,
    week ? `Week of ${range(week.start_date, week.end_date)}` : null,
    renamed ? `was ${pos.picked_ticker}` : pos.rollovers.length ? `from ${pos.picked_ticker}` : null,
    pos.status === "cash" ? `stopped ${pos.holding.last_trade_date ? day(pos.holding.last_trade_date) : ""}, held as cash` : null,
    pos.status === "rolling" && pos.rolling_into ? `into ${pos.rolling_into.ticker} at the open ${day(pos.rolling_into.bought_on)}` : null,
    pos.status === "held" && pos.holding.buy_price ? `bought ${price(pos.holding.buy_price)}` : null,
  ].filter(Boolean).join(" · ");
  return (
    <>
      <Row
        href={pos.status === "cash" ? undefined : stockHref(pos.holding.ticker)}
        lead={<Monogram ticker={pos.holding.ticker} />}
        title={<>{pos.holding.ticker}{badge}{pos.status === "cash" && mine && !shared && <button className="btn small" onClick={() => setRolling(true)}>Roll over</button>}</>}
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
          <input id="roll-ticker" className="input" placeholder="New ticker" value={ticker} autoComplete="off" spellCheck={false}
            onChange={(e) => { setTicker(e.target.value.toUpperCase()); setError(null); }} />
          <span className={`hint ${error ? "bad" : ""}`}>{error ?? "Any allowed US common stock."}</span>
        </div>
        <div className="row-wrap" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn primary" disabled={!ticker.trim() || roll.isPending}>{roll.isPending ? "Saving…" : "Confirm"}</button>
        </div>
      </form>
    </Modal>
  );
}

/** Players compared: each personal portfolio's value vs dollars put in. */
function Compared({ people }: { people: Participant[] }) {
  const qs = usePortfolios(people.map((p) => p.id));
  const data = qs.map((q) => q.data).filter((d): d is Portfolio => Boolean(d?.participant) && Number(d!.dollars_in) > 0);
  return (
    <Card label="Players compared">
      {qs.some((q) => q.isPending) ? <SkeletonRows /> : data.length === 0 ? <Empty>Nothing to compare until the first picks are priced.</Empty> : (
        <div className="list">
          {[...data].sort((a, b) => Number(b.value) - Number(a.value)).map((d) => (
            <Row key={d.participant!.id} lead={<Avatar p={d.participant!} />} title={d.participant!.display_name}
              meta={`${money(d.dollars_in)} in`} value={money(d.value)} sub={<Return v={ratio(d.gain, d.dollars_in)} />} />
          ))}
        </div>
      )}
    </Card>
  );
}

// ---------- the Wheel's portfolio: its own entry, never part of Shared ----------

function WheelPortfolioView() {
  const q = useWheelPortfolio();
  const weeks = useWeeks();
  const weekById = new Map((weeks.data ?? []).map((w) => [w.id, w]));
  const label = `${WHEEL_NAME}'s portfolio`;
  if (q.isPending) return <div className="grid"><Card hero label={label}><Skeleton h={40} w="35%" /></Card><Card label="Holdings"><SkeletonRows /></Card></div>;
  if (q.isError) return <Card label={label}><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const p = q.data;
  const count = p.positions.length + p.not_yet_priced.length;
  return (
    <div className="grid">
      <div className="grid split">
        <Hero p={p} label={label} idle={`Each week ${WHEEL_REF} puts $1 into its stock at the open on the first day of the week.`} />
        <Card label="How it works">
          <div className="list">
            <Row
              lead={<WheelAvatar />}
              title="A random benchmark"
              meta={`$1 in every stock ${WHEEL_REF} landed on, bought at its week's first open and held forever. A stock that stops trading stays cash. Nobody's money: it's never part of Shared.`}
            />
          </div>
        </Card>
      </div>
      <Card label="Holdings" right={<span className="meta">{count} position{count === 1 ? "" : "s"}</span>}>
        {count === 0 ? (
          <Empty>No stocks yet. It lands on one when the first week's picks lock.</Empty>
        ) : (
          <div className="list">
            {[...p.positions].reverse().map((pos) => (
              <WheelHoldingRow key={pos.week_id} pos={pos} week={weekById.get(pos.week_id)} />
            ))}
            {p.not_yet_priced.map((n) => (
              <Row
                key={`p-${n.week_id}`}
                href={stockHref(n.ticker)}
                lead={<Monogram ticker={n.ticker} />}
                title={<>{n.ticker}<Badge kind="warn">Awaiting prices</Badge></>}
                meta={`Bought at the open ${day(n.bought_on)} · priced after the close`}
              />
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

function WheelHoldingRow({ pos, week }: { pos: WheelHolding; week: WeekSummary | undefined }) {
  const cash = pos.status === "cash";
  const meta = [
    week ? `Week of ${range(week.start_date, week.end_date)}` : null,
    pos.holding.ticker !== pos.picked_ticker ? `was ${pos.picked_ticker}` : null,
    cash ? `stopped ${pos.holding.last_trade_date ? day(pos.holding.last_trade_date) : ""}, held as cash` : null,
    !cash && pos.holding.buy_price ? `bought ${price(pos.holding.buy_price)}` : null,
  ].filter(Boolean).join(" · ");
  return (
    <Row
      href={cash ? undefined : stockHref(pos.holding.ticker)}
      lead={<Monogram ticker={pos.holding.ticker} />}
      title={<>{pos.holding.ticker}{cash && <Badge kind="warn">Cash</Badge>}</>}
      meta={meta}
      value={money(pos.value)}
      sub={<Return v={ratio(pos.gain, pos.cost)} />}
    />
  );
}
