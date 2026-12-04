// The Wheel's page (context/WHEEL_PLAN.md W4): a slot machine that lands on this week's Wheel
// stock when you open it, and pulls a random stock just for fun; the stock's details; each
// player's record against the Wheel; and its portfolio.
import { useMutation } from "@tanstack/react-query";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { ApiError, api } from "../api/client";
import { useCurrentWeek, useRunningWeek, useWeeks, useWheelPortfolio, useWheelReel } from "../api/hooks";
import { useOverview, type Overview } from "../api/research";
import type { RunningWheel, WeekSummary, WheelHolding, WheelPull } from "../api/types";
import { RouletteWheel } from "../components/RouletteWheel";
import { SlotMachine } from "../components/SlotMachine";
import { Badge, Card, Empty, ErrorNote, Monogram, Return, Row, Skeleton, SkeletonRows, Tabs } from "../components/ui";
import { bigMoney, day, errorMessage, money, price, range, when, whenLong } from "../lib/format";
import { safeUrl, stockHref } from "../lib/research";
import { WHEEL_NAME, WHEEL_REF, poolText } from "../lib/wheel";
import { VsWheel } from "./Standings";

/** Shown on the reels if the sample can't be loaded: decoration only. */
const FALLBACK_REEL = ["AAPL", "KO", "F", "NVDA", "DIS", "PLTR", "XOM", "MSFT", "T", "NKE", "AMD", "JPM"];

type Showing = { kind: "week" } | { kind: "pull"; pull: WheelPull };

// Slots or roulette: each player's choice, kept on this device.
type Machine = "slots" | "roulette";
const MACHINE_KEY = "jongstocken-wheel-machine";
const savedMachine = (): Machine => {
  try {
    return localStorage.getItem(MACHINE_KEY) === "roulette" ? "roulette" : "slots";
  } catch {
    return "slots";
  }
};

export default function Wheel() {
  const running = useRunningWeek();
  const current = useCurrentWeek();
  const reel = useWheelReel();
  const [showing, setShowing] = useState<Showing>({ kind: "week" });
  const [spinId, setSpinId] = useState(0);
  const [landed, setLanded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [machine, setMachine] = useState<Machine>(savedMachine);

  const r = running.data;
  const weekWheel = r && r.wheel.status === "spun" ? r.wheel : null;
  const target = showing.kind === "pull" ? showing.pull.ticker : weekWheel?.ticker ?? null;
  const ready = !running.isPending && !reel.isPending;

  // Opening the page spins the reels onto this week's stock, once.
  useEffect(() => {
    if (ready && weekWheel && spinId === 0) setSpinId(1);
  }, [ready, weekWheel, spinId]);

  const pull = useMutation({
    mutationFn: () => api<WheelPull>("/wheel/pull"),
    onMutate: () => setError(null),
    onSuccess: (p) => {
      setShowing({ kind: "pull", pull: p });
      setLanded(false);
      setSpinId((n) => n + 1);
    },
    onError: (err) => setError(errorMessage(err instanceof ApiError ? err.code : undefined)),
  });

  const showWeek = () => {
    setShowing({ kind: "week" });
    setLanded(false);
    setSpinId((n) => n + 1);
  };
  const onLanded = useCallback(() => setLanded(true), []);
  // Switching machines replays the stock on the payline on the new one.
  const switchMachine = (m: Machine) => {
    setMachine(m);
    try {
      localStorage.setItem(MACHINE_KEY, m);
    } catch {
      /* private mode: just don't remember */
    }
    if (spinId > 0) {
      setLanded(false);
      setSpinId((n) => n + 1);
    }
  };
  const spinning = spinId > 0 && !landed;
  const busy = pull.isPending || spinning || !ready;

  const next = current.data?.accepting_picks ? current.data : null;
  const machineLabel = target ? `${showing.kind === "pull" ? "Pulled" : "This week's stock is"} ${target}` : "Not spun yet";
  const caption =
    showing.kind === "pull"
      ? `Just for fun: ${poolText(showing.pull.pool_size)}. It doesn't count for anything.`
      : weekWheel && r
        ? `This week's stock, ${range(r.week.start_date, r.week.end_date)}: ${poolText(weekWheel.pool_size)} nobody picked.`
        : r && r.wheel.status === "waiting"
          ? "This week's spin happens just after picks lock. Check back soon."
          : next
            ? `This week's spin: ${whenLong(next.wheel.spins_at)}, when picks lock.`
            : "It spins when picks lock.";

  return (
    <>
      <div className="page-head" style={{ flexWrap: "wrap" }}>
        <h1 className="page-title">{WHEEL_NAME}</h1>
        <Tabs
          segmented
          label="Machine"
          value={machine}
          onChange={switchMachine}
          options={[
            { value: "slots", label: "Slots" },
            { value: "roulette", label: "Roulette" },
          ]}
        />
      </div>
      <div className="grid">
        <div className="grid split">
          <Card
            hero
            label={showing.kind === "pull" ? "Just for fun" : "This week's spin"}
            right={showing.kind === "pull" ? <Badge kind="neutral">Doesn't count</Badge> : weekWheel ? <Badge kind="info">This week</Badge> : null}
          >
            {machine === "roulette" ? (
              <RouletteWheel target={target} spinId={spinId} onLanded={onLanded} label={machineLabel} />
            ) : (
              <SlotMachine
                target={target}
                spinId={spinId}
                filler={reel.data?.tickers.length ? reel.data.tickers : FALLBACK_REEL}
                onLanded={onLanded}
                onPull={() => pull.mutate()}
                busy={busy}
                label={machineLabel}
              />
            )}
            <p className="meta" style={{ margin: "12px 0" }}>{caption}</p>
            <div className="row-wrap">
              <button type="button" className="btn primary" onClick={() => pull.mutate()} disabled={busy}>
                {pull.isPending ? "Pulling…" : spinning ? "Spinning…" : machine === "roulette" ? "Spin the wheel" : "Pull the lever"}
              </button>
              {showing.kind === "pull" && weekWheel && (
                <button type="button" className="btn" onClick={showWeek} disabled={spinning}>
                  Back to this week's
                </button>
              )}
            </div>
            {error && <p className="hint bad" role="alert" style={{ margin: "8px 0 0" }}>{error}</p>}
          </Card>
          <Details showing={showing} weekWheel={weekWheel} landed={landed || spinId === 0} spinning={spinning} />
        </div>
        <div className="grid halves">
          <VsWheel scope="overall" />
          <WheelPortfolioCard />
        </div>
      </div>
    </>
  );
}

// ---------- the stock on the payline ----------

function Details({ showing, weekWheel, landed, spinning }: {
  showing: Showing;
  weekWheel: RunningWheel | null;
  landed: boolean;
  spinning: boolean;
}) {
  const ticker = showing.kind === "pull" ? showing.pull.ticker : weekWheel?.ticker ?? null;
  if (spinning) return <Card label="Landing on…"><Skeleton h={40} w="60%" /><div style={{ height: 12 }} /><SkeletonRows n={2} /></Card>;
  if (!ticker || !landed)
    return (
      <Card label="The stock">
        <Empty>Pull the lever or spin the wheel for a random stock, any one you could pick. It doesn't count for anything.</Empty>
      </Card>
    );
  return <StockDetails ticker={ticker} showing={showing} weekWheel={weekWheel} />;
}

function StockDetails({ ticker, showing, weekWheel }: { ticker: string; showing: Showing; weekWheel: RunningWheel | null }) {
  const o = useOverview(ticker);
  const taken = showing.kind === "pull" ? showing.pull.taken_by : null;
  const label = showing.kind === "pull" ? "You pulled" : `${WHEEL_NAME} landed on`;
  return (
    <Card label={label} right={taken ? <Badge kind="warn">Picked by {taken.display_name}</Badge> : null}>
      <div className="stack" style={{ gap: 14 }}>
        <div className="row-wrap" style={{ gap: 12, flexWrap: "nowrap" }}>
          <Logo o={o.data} ticker={ticker} />
          <div className="stack" style={{ gap: 2, minWidth: 0 }}>
            <span className="strong">{o.data?.name ?? (showing.kind === "pull" ? showing.pull.name : null) ?? ticker}</span>
            <span className="meta">
              <span className="mono">{ticker}</span>
              {` · ${o.data?.exchange ?? (showing.kind === "pull" ? showing.pull.exchange : "")}`}
            </span>
          </div>
        </div>
        {o.isPending ? (
          <SkeletonRows n={2} />
        ) : o.isError ? (
          <ErrorNote error={o.error} retry={() => o.refetch()} />
        ) : (
          <div className="kv-grid two">
            <Stat label="Price">{price(o.data.price)}</Stat>
            <Stat label="Today"><Return v={o.data.change_pct} /></Stat>
            <Stat label="Market cap">{bigMoney(o.data.market_cap)}</Stat>
            <Stat label="Industry">{o.data.industry ?? "—"}</Stat>
          </div>
        )}
        {showing.kind === "week" && weekWheel && (
          <div className="kv-grid two">
            <Stat label="This week so far"><Return v={weekWheel.return_so_far} /></Stat>
            <Stat label="Landed">{weekWheel.spun_at ? when(weekWheel.spun_at) : "—"}</Stat>
          </div>
        )}
        <span className="meta">
          <Link className="text-link" to={stockHref(ticker)}>Research {ticker}</Link>
          {showing.kind === "pull" && !taken ? " · free to pick this week" : ""}
        </span>
      </div>
    </Card>
  );
}

const Stat = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="kv">
    <span className="micro">{label}</span>
    <span className="strong">{children}</span>
  </div>
);

function Logo({ o, ticker }: { o: Overview | undefined; ticker: string }) {
  const [broken, setBroken] = useState(false);
  const src = safeUrl(o?.logo ?? null);
  if (!src || broken) return <Monogram ticker={ticker} />;
  return <img className="logo" src={src} alt="" onError={() => setBroken(true)} />;
}

// ---------- its portfolio: $1 per spin, never part of Shared ----------

const ratio = (gain: string, cost: string) => (Number(cost) ? Number(gain) / Number(cost) : 0);

function WheelPortfolioCard() {
  const q = useWheelPortfolio();
  const weeks = useWeeks();
  const weekById = new Map((weeks.data ?? []).map((w) => [w.id, w]));
  const label = "Its portfolio";
  if (q.isPending) return <Card label={label}><SkeletonRows /></Card>;
  if (q.isError) return <Card label={label}><ErrorNote error={q.error} retry={() => q.refetch()} /></Card>;
  const p = q.data;
  const count = p.positions.length + p.not_yet_priced.length;
  return (
    <Card label={label} right={<span className="meta">{count} position{count === 1 ? "" : "s"}</span>}>
      {Number(p.dollars_in) > 0 && (
        <div className="stack" style={{ gap: 4, marginBottom: 8 }}>
          <span className="hero-num" style={{ fontSize: 28 }}>{money(p.value)}</span>
          <span className="meta">
            <Return v={ratio(p.gain, p.dollars_in)} /> · {money(p.gain, true)} on {money(p.dollars_in)} put in
            {Number(p.cash) > 0 ? ` · ${money(p.cash)} in cash` : ""}
          </span>
        </div>
      )}
      {count === 0 ? (
        <Empty>No stocks yet. {WHEEL_NAME} puts $1 into each stock it lands on, from the first week.</Empty>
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
      <p className="meta" style={{ margin: "12px 0 0" }}>
        $1 in every stock {WHEEL_REF} landed on, held forever; a stock that stops trading stays cash. Nobody's money, and never part of Shared.
        {p.valued_as_of ? ` Valued at the close ${day(p.valued_as_of)}.` : ""}
      </p>
    </Card>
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
