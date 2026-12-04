import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { ApiError, api } from "../api/client";
import { useCurrentWeek, useMe, useRunningWeek } from "../api/hooks";
import { useWatchlist, useWeekEarnings, type EarningsEvent } from "../api/research";
import type { Participant, Pick, TickerCheck, Week } from "../api/types";
import { LiveBars } from "../components/charts/LiveBars";
import {
  Avatar,
  Badge,
  Card,
  Countdown,
  Empty,
  ErrorNote,
  Monogram,
  Return,
  Row,
  Skeleton,
  SkeletonRows,
  useToast,
} from "../components/ui";
import { day, errorMessage, price, range, when, whenLong } from "../lib/format";
import { playerColor } from "../lib/players";
import { weekdayShort } from "../lib/research";
import { EarningsBadge, earningsNote } from "./research/parts";

/** The Research page of a picked stock (R4). */
const stockHref = (ticker: string) => `/research/${encodeURIComponent(ticker)}`;

/** "Research AAPL", and when it reports earnings during the week. */
function PickExtras({ ticker, e }: { ticker: string; e: EarningsEvent | undefined }) {
  return (
    <span className="meta">
      {e && <>{earningsNote(e)} · </>}
      <Link className="text-link" to={stockHref(ticker)}>Research {ticker}</Link>
    </span>
  );
}

export default function ThisWeek() {
  return (
    <>
      <div className="page-head">
        <h1 className="page-title">This week</h1>
      </div>
      <div className="grid">
        <YourPick />
        <div className="grid halves">
          <NextPicks />
          <RunningNow />
        </div>
      </div>
    </>
  );
}

// ---------- hero: your pick ----------

function YourPick() {
  const week = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(week.data);
  if (week.isPending || me.isPending)
    return (
      <Card label="Your pick">
        <Skeleton h={28} w="40%" />
        <div style={{ height: 12 }} />
        <Skeleton h={44} />
      </Card>
    );
  if (week.isError || me.isError) return <Card label="Your pick"><ErrorNote error={week.error ?? me.error} retry={() => { week.refetch(); me.refetch(); }} /></Card>;
  if (!week.data) return <Card label="Your pick"><p className="hero-num" style={{ margin: 0 }}>The first week opens soon</p></Card>;

  const w = week.data;
  const mine = w.picks.find((p) => p.participant.id === me.data.id) ?? null;
  return (
    <Card
      label={`Your pick · week of ${range(w.start_date, w.end_date)}`}
      right={w.accepting_picks ? <Badge kind="info">Open</Badge> : <Badge kind="neutral">Locked</Badge>}
    >
      {w.accepting_picks ? (
        <PickForm week={w} me={me.data} mine={mine} earnings={earnings} />
      ) : (
        <LockedPick mine={mine} e={mine ? earnings.get(mine.ticker) : undefined} />
      )}
    </Card>
  );
}

function LockedPick({ mine, e }: { mine: Pick | null; e: EarningsEvent | undefined }) {
  return (
    <div className="stack">
      <span className="hero-num">{mine ? mine.ticker : "No pick"}</span>
      <span className="meta">{mine ? "Locked in. Results after the week ends." : "Missed: counts as the week's worst return."}</span>
      {mine && <PickExtras ticker={mine.ticker} e={e} />}
    </div>
  );
}

function useTickerCheck(raw: string) {
  const [state, setState] = useState<{ ticker: string; check: TickerCheck | null; busy: boolean }>({ ticker: "", check: null, busy: false });
  useEffect(() => {
    const t = raw.trim().toUpperCase();
    if (!t) {
      setState({ ticker: "", check: null, busy: false });
      return;
    }
    setState((s) => ({ ...s, ticker: t, busy: true }));
    let live = true;
    const timer = setTimeout(async () => {
      try {
        const check = await api<TickerCheck>(`/tickers/${encodeURIComponent(t)}`);
        if (live) setState({ ticker: t, check, busy: false });
      } catch {
        if (live) setState({ ticker: t, check: null, busy: false });
      }
    }, 300);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [raw]);
  return state;
}

function PickForm({ week, me, mine, earnings }: {
  week: Week;
  me: Participant;
  mine: Pick | null;
  earnings: Map<string, EarningsEvent>;
}) {
  const [editing, setEditing] = useState(mine === null);
  const [raw, setRaw] = useState("");
  const [serverError, setServerError] = useState<string | null>(null);
  const check = useTickerCheck(raw);
  const toast = useToast();
  const qc = useQueryClient();

  const save = useMutation({
    mutationFn: (ticker: string) =>
      api<Pick>(`/weeks/${week.id}/picks/${me.id}`, { method: "PUT", body: JSON.stringify({ ticker }) }),
    onSuccess: (pick) => {
      toast(`Pick saved: ${pick.ticker}`);
      setEditing(false);
      setRaw("");
      qc.invalidateQueries({ queryKey: ["weeks"] });
    },
    onError: (err) => {
      setServerError(errorMessage(err instanceof ApiError ? err.code : undefined));
      if (err instanceof ApiError && err.code === "pick_locked") qc.invalidateQueries({ queryKey: ["weeks"] });
    },
  });

  useEffect(() => {
    setServerError(null);
  }, [raw]);

  if (!editing && mine) {
    return (
      <div className="row-wrap" style={{ justifyContent: "space-between" }}>
        <div className="stack">
          <span className="hero-num">{mine.ticker}</span>
          <span className="meta">
            Saved {when(mine.updated_at)} · <Countdown at={week.lock_at} />
          </span>
          <PickExtras ticker={mine.ticker} e={earnings.get(mine.ticker)} />
        </div>
        <button className="btn" onClick={() => setEditing(true)}>Change</button>
      </div>
    );
  }

  const taken = week.picks.find((p) => p.participant.id !== me.id && p.ticker === check.check?.ticker);
  const ok = check.check?.allowed && !taken && check.ticker === raw.trim().toUpperCase();
  let hint: { text: string; tone: "" | "good" | "bad" } = { text: `Locks ${whenLong(week.lock_at)}`, tone: "" };
  if (serverError) hint = { text: serverError, tone: "bad" };
  else if (check.busy) hint = { text: "Checking…", tone: "" };
  else if (taken) hint = { text: `${taken.participant.display_name} already picked ${taken.ticker}. Pick another.`, tone: "bad" };
  else if (check.check?.allowed) {
    const reports = earnings.get(check.check.ticker);
    hint = {
      text: [
        check.check.name
          ? `${check.check.name} · ${check.check.exchange ?? ""}`
          : `${check.check.ticker}${check.check.exchange ? ` on ${check.check.exchange}` : ""} · allowed`,
        reports ? earningsNote(reports) : null,
      ]
        .filter(Boolean)
        .join(" · "),
      tone: "good",
    };
  }
  else if (check.check) hint = { text: errorMessage(check.check.reason ?? undefined), tone: "bad" };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ok && check.check) save.mutate(check.check.ticker);
  };

  return (
    <form onSubmit={submit} className="stack" style={{ gap: 12 }}>
      <div className="row-wrap" style={{ justifyContent: "space-between" }}>
        <span className="meta">
          {mine ? <>Current pick <strong style={{ color: "var(--text)" }}>{mine.ticker}</strong> · </> : null}
          <Countdown at={week.lock_at} />
        </span>
      </div>
      <div className="pick-form">
        <div className="field">
          <label className="sr-only" htmlFor="ticker">Ticker</label>
          <input
            id="ticker"
            className="input"
            placeholder="Ticker, e.g. NVDA"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            value={raw}
            maxLength={12}
            onChange={(e) => setRaw(e.target.value.toUpperCase())}
            aria-describedby="ticker-hint"
            autoFocus={!mine}
          />
          <span id="ticker-hint" className={`hint ${hint.tone}`} aria-live="polite">{hint.text}</span>
        </div>
        <button className="btn primary" type="submit" disabled={!ok || save.isPending}>
          {save.isPending ? "Saving…" : mine ? "Save" : "Submit pick"}
        </button>
      </div>
      <WatchlistChoices week={week} me={me} mine={mine} earnings={earnings} onChoose={setRaw} />
      {mine && (
        <div>
          <button type="button" className="btn small" onClick={() => { setEditing(false); setRaw(""); }}>Keep {mine.ticker}</button>
        </div>
      )}
    </form>
  );
}

/** Your Research watchlist as one-tap choices: a tap fills the ticker box, and the usual
 * check and Submit still apply (R6). Stocks someone else picked are greyed out. */
function WatchlistChoices({ week, me, mine, earnings, onChoose }: {
  week: Week;
  me: Participant;
  mine: Pick | null;
  earnings: Map<string, EarningsEvent>;
  onChoose: (ticker: string) => void;
}) {
  const list = useWatchlist();
  if (!list.data) return null; // loading or failed: the form works without it
  if (list.data.length === 0)
    return (
      <span className="meta">
        Stocks you <Link className="text-link" to="/research">Watch in Research</Link> show up here for a one-tap pick.
      </span>
    );
  return (
    <div className="stack" style={{ gap: 6 }}>
      <span className="micro">From your watchlist</span>
      <div className="row-wrap" style={{ gap: 6 }}>
        {list.data.map((w) => {
          const taken = week.picks.find((p) => p.participant.id !== me.id && p.ticker === w.ticker);
          const current = mine?.ticker === w.ticker;
          const e = earnings.get(w.ticker);
          return (
            <button
              key={w.ticker}
              type="button"
              className="btn small"
              disabled={Boolean(taken) || current}
              title={taken ? `${taken.participant.display_name} picked ${w.ticker}` : current ? "Your current pick" : undefined}
              onClick={() => onChoose(w.ticker)}
            >
              {w.ticker}
              {e ? ` · Earnings ${weekdayShort(e.date)}` : ""}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ---------- next week's picks (the open week) ----------

function NextPicks() {
  const week = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(week.data);
  const label = week.data ? `Picks · ${range(week.data.start_date, week.data.end_date)}` : "Picks";
  if (week.isPending) return <Card label="Picks"><SkeletonRows /></Card>;
  if (week.isError) return <Card label="Picks"><ErrorNote error={week.error} retry={() => week.refetch()} /></Card>;
  if (!week.data) return <Card label="Picks"><Empty>No week is taking picks yet.</Empty></Card>;
  const w = week.data;
  const rows = [
    ...w.picks.map((p) => ({ p: p.participant, pick: p as Pick | null })),
    ...w.missing.map((p) => ({ p, pick: null as Pick | null })),
  ].sort((a, b) => a.p.id - b.p.id);
  return (
    <Card label={label} right={<Countdown at={w.lock_at} />}>
      <div className="list">
        {rows.map(({ p, pick }) => (
          <Row
            key={p.id}
            href={pick ? stockHref(pick.ticker) : undefined}
            lead={<Avatar p={p} />}
            title={<>{p.display_name}{pick && <EarningsBadge e={earnings.get(pick.ticker)} />}</>}
            meta={[p.id === me.data?.id ? "You" : null, pick ? `Changed ${when(pick.updated_at)}` : null].filter(Boolean).join(" · ") || undefined}
            value={pick ? pick.ticker : w.accepting_picks ? <Badge kind="neutral">No pick yet</Badge> : <Badge kind="warn">Missing</Badge>}
          />
        ))}
      </div>
    </Card>
  );
}

// ---------- running now (the locked week) ----------

function RunningNow() {
  const running = useRunningWeek();
  const current = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(running.data && !running.data.ended ? running.data.week : null);
  if (running.isPending) return <Card label="Running now"><SkeletonRows /></Card>;
  if (running.isError) return <Card label="Running now"><ErrorNote error={running.error} retry={() => running.refetch()} /></Card>;
  const r = running.data;
  if (!r) {
    const first = current.data;
    return (
      <Card label="Running now">
        <Empty>
          {first ? `Nothing running yet. Week 1 starts ${day(first.start_date)} at the open, once picks lock.` : "Nothing running yet."}
        </Empty>
      </Card>
    );
  }
  const status = !r.started ? (
    <Badge kind="neutral">Starts {day(r.week.start_date)}</Badge>
  ) : r.ended ? (
    <Badge kind="warn">Awaiting results</Badge>
  ) : (
    <Badge kind="info">Running</Badge>
  );
  const latest = r.picks.map((p) => p.as_of).filter((t): t is string => Boolean(t)).sort().at(-1);
  const anyLive = r.picks.some((p) => p.source === "live");
  return (
    <Card label={`Running · ${range(r.week.start_date, r.week.end_date)}`} right={status}>
      {r.started && r.picks.some((p) => p.return_pct !== null) && (
        <LiveBars
          data={r.picks.map((p) => ({
            key: String(p.participant.id),
            label: p.participant.display_name,
            color: playerColor(p.participant.id),
            value: p.return_pct === null ? null : Number(p.return_pct),
          }))}
        />
      )}
      <div className="list">
        {r.picks.map((p) => (
          <Row
            key={p.participant.id}
            href={stockHref(p.ticker)}
            lead={<Monogram ticker={p.ticker} />}
            title={<>{p.ticker} <span className="meta" style={{ fontWeight: 400 }}>{p.participant.display_name}{p.participant.id === me.data?.id ? " (You)" : ""}</span><EarningsBadge e={earnings.get(p.ticker)} /></>}
            meta={p.start_price ? `${price(p.start_price)} → ${price(p.latest_price)}` : p.latest_price ? `Now ${price(p.latest_price)} · start price after the close` : "Start price after the first close"}
            value={<Return v={p.return_pct} />}
          />
        ))}
        {r.missing.map((p) => (
          <Row key={p.id} lead={<Avatar p={p} />} title={p.display_name} meta="Missed: counts as the week's worst return" value={<Badge kind="warn">Missing</Badge>} />
        ))}
      </div>
      {latest && (
        <p className="meta" style={{ margin: "12px 0 0" }}>
          {anyLive ? `Live as of ${when(latest)}` : `As of the close ${when(latest)} · live prices update every 15 min in market hours`}
          {r.ended ? " · provisional until results are final" : ""}
        </p>
      )}
    </Card>
  );
}
