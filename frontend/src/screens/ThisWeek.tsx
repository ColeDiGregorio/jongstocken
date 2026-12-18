import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { ApiError, api } from "../api/client";
import { useCurrentWeek, useMe, useRunningWeek } from "../api/hooks";
import { useWatchlist, useWeekEarnings, type EarningsEvent } from "../api/research";
import type { Participant, Pick, RunningWeek, TickerCheck, Week, WildcardCheck, WildcardPick } from "../api/types";
import { PickSheet, type SheetTab } from "../components/PickSheet";
import { WheelBenchmarkRow } from "../components/WheelParts";
import { StatusBadge, WildcardPickRows, WildcardPlaceRows, seenText } from "../components/WildcardParts";
import { LiveBars } from "../components/charts/LiveBars";
import {
  Avatar,
  Badge,
  Card,
  Countdown,
  Empty,
  ErrorNote,
  Rule,
  Skeleton,
  SkeletonRows,
  Tabs,
  useToast,
} from "../components/ui";
import { day, errorMessage, price, range, when, whenLong } from "../lib/format";
import { playerColor } from "../lib/players";
import { stockHref, weekdayShort } from "../lib/research";
import { sortRunningPicks, todayHeadline } from "../lib/today";
import { aheadOf } from "../lib/wheel";
import { WAGERS, WILDCARD_NAME, stakeText, wagerText, wildcardError } from "../lib/wildcard";
import { EarningsBadge, earningsNote } from "./research/parts";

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
  const running = useRunningWeek();
  const current = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(current.data);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [sheetTab, setSheetTab] = useState<SheetTab>("pick");

  const { kicker, headline } = todayHeadline(running.data, current.data);
  const statusBadge = running.data ? (
    !running.data.started ? (
      <Badge kind="neutral">Starts {day(running.data.week.start_date)}</Badge>
    ) : running.data.ended ? (
      <Badge kind="warn">Awaiting results</Badge>
    ) : (
      <Badge kind="info" pulse>Running</Badge>
    )
  ) : current.data?.accepting_picks ? (
    <Badge kind="good">Picks open</Badge>
  ) : null;

  const openWeek = current.data?.accepting_picks ? current.data : null;
  const openWildcard = openWeek && openWeek.wildcard.rule ? openWeek : null;
  const myOpenPick = openWeek && me.data ? openWeek.picks.find((p) => p.participant.id === me.data.id) ?? null : null;
  const myOpenWildcard =
    openWildcard && me.data ? openWildcard.wildcard.picks.find((p) => p.participant.id === me.data.id) ?? null : null;

  const openSheet = (tab: SheetTab) => {
    setSheetTab(tab);
    setSheetOpen(true);
  };

  return (
    <>
      <header className="today-head">
        <div className="today-head-top">
          <span className="micro">{kicker}</span>
          {statusBadge}
        </div>
        <h1 className="today-headline">{headline}</h1>
      </header>

      <div className="today-grid">
        {/* Left 7 cols: Live Running Week */}
        <div className="today-main">
          <RunningNow />
        </div>

        {/* Right 5 cols: Open Week Action Column */}
        <aside className="today-rail" aria-label="Open week actions">
          {/* Phone (< 768px): Compact thumb-zone slip trigger */}
          {openWeek && me.data && (
            <section className="card hero phone-slip">
              <div className="phone-slip-row">
                <div className="stack" style={{ gap: 2 }}>
                  <span className="micro">Your week slip · {range(openWeek.start_date, openWeek.end_date)}</span>
                  <div className="row-wrap" style={{ gap: 8 }}>
                    <span className="mono strong" style={{ fontSize: 18 }}>
                      {myOpenPick ? myOpenPick.ticker : "No pick yet"}
                    </span>
                    {!myOpenPick && <Badge kind="urgent">Missing</Badge>}
                    {openWildcard && (
                      <span className="meta">
                        · {WILDCARD_NAME}:{" "}
                        <strong className="mono" style={{ color: "var(--text)" }}>
                          {myOpenWildcard ? `${myOpenWildcard.ticker} (${myOpenWildcard.wager}pt)` : "—"}
                        </strong>
                      </span>
                    )}
                  </div>
                  <Countdown at={openWeek.lock_at} />
                </div>
                <button
                  type="button"
                  className="btn primary small"
                  onClick={() => openSheet("pick")}
                >
                  {myOpenPick ? "Edit slip" : "Make pick"}
                </button>
              </div>
              {openWildcard && (
                <button
                  type="button"
                  className="phone-slip-wc"
                  onClick={() => openSheet("wildcard")}
                >
                  <span className="micro">{WILDCARD_NAME}</span>
                  <span className="meta">“{openWildcard.wildcard.rule!.label}”</span>
                  <span className="meta strong" style={{ color: "var(--claret)" }}>Edit →</span>
                </button>
              )}
            </section>
          )}

          {/* Desktop & Tablet (and locked/empty fallback on phone): Inline Pick + Wildcard panels */}
          <div className={openWeek ? "desktop-only-action stack" : "stack"} style={{ gap: 16 }}>
            <YourPick />
            <WildcardOpenCard />
          </div>

          <NextPicks />
        </aside>
      </div>

      {/* Phone Thumb-Zone Bottom Sheet */}
      {openWeek && me.data && (
        <PickSheet
          open={sheetOpen}
          tab={sheetTab}
          onTabChange={setSheetTab}
          hasWildcard={Boolean(openWildcard)}
          title={`Week ${openWeek.id} · ${range(openWeek.start_date, openWeek.end_date)}`}
          onClose={() => setSheetOpen(false)}
          pickContent={
            <PickForm
              week={openWeek}
              me={me.data}
              mine={myOpenPick}
              earnings={earnings}
              defaultEditing
              onSaved={() => setSheetOpen(false)}
            />
          }
          wildcardContent={
            openWildcard ? (
              <WildcardOpen
                week={openWildcard}
                me={me.data}
                defaultEditing
                onSaved={() => setSheetOpen(false)}
              />
            ) : undefined
          }
        />
      )}
    </>
  );
}

// ---------- open pick panel ----------

function YourPick() {
  const week = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(week.data);
  if (week.isPending || me.isPending)
    return (
      <Card hero label="Your pick">
        <Skeleton h={28} w="40%" />
        <div style={{ height: 12 }} />
        <Skeleton h={44} />
      </Card>
    );
  if (week.isError || me.isError)
    return (
      <Card hero label="Your pick">
        <ErrorNote error={week.error ?? me.error} retry={() => { week.refetch(); me.refetch(); }} />
      </Card>
    );
  if (!week.data)
    return (
      <Card hero label="Your pick">
        <p className="hero-num" style={{ margin: 0 }}>The first week opens soon</p>
      </Card>
    );

  const w = week.data;
  const mine = w.picks.find((p) => p.participant.id === me.data.id) ?? null;
  return (
    <Card
      hero
      label={`Your pick · ${range(w.start_date, w.end_date)}`}
      right={w.accepting_picks ? <Badge kind="good">Open</Badge> : <Badge kind="neutral">Locked</Badge>}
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
  const [state, setState] = useState<{ ticker: string; check: TickerCheck | null; busy: boolean }>({
    ticker: "",
    check: null,
    busy: false,
  });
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

function PickForm({
  week,
  me,
  mine,
  earnings,
  defaultEditing = false,
  onSaved,
}: {
  week: Week;
  me: Participant;
  mine: Pick | null;
  earnings: Map<string, EarningsEvent>;
  defaultEditing?: boolean;
  onSaved?: () => void;
}) {
  const [editing, setEditing] = useState(defaultEditing || mine === null);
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
      onSaved?.();
    },
    onError: (err) => {
      setServerError(errorMessage(err instanceof ApiError ? err.code : undefined));
      if (err instanceof ApiError && err.code === "pick_locked") qc.invalidateQueries({ queryKey: ["weeks"] });
    },
  });

  useEffect(() => {
    setServerError(null);
  }, [raw]);

  const chooseWatchlist = (ticker: string) => {
    setEditing(true);
    setRaw(ticker);
  };

  if (!editing && mine) {
    return (
      <div className="stack" style={{ gap: 14 }}>
        <div className="row-wrap" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
          <div className="stack">
            <span className="hero-num">{mine.ticker}</span>
            <span className="meta">
              Saved {when(mine.updated_at)} · <Countdown at={week.lock_at} />
            </span>
            <PickExtras ticker={mine.ticker} e={earnings.get(mine.ticker)} />
          </div>
          <button type="button" className="btn primary small" onClick={() => setEditing(true)}>
            Change
          </button>
        </div>
        <WatchlistChoices week={week} me={me} mine={mine} earnings={earnings} onChoose={chooseWatchlist} />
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
  } else if (check.check) hint = { text: errorMessage(check.check.reason ?? undefined), tone: "bad" };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ok && check.check) save.mutate(check.check.ticker);
  };

  return (
    <form onSubmit={submit} className="stack" style={{ gap: 12 }}>
      <div className="row-wrap" style={{ justifyContent: "space-between" }}>
        <span className="meta">
          {mine ? <>Current pick <strong className="mono" style={{ color: "var(--text)" }}>{mine.ticker}</strong> · </> : null}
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
            autoFocus={!mine || defaultEditing}
          />
          <span id="ticker-hint" className={`hint ${hint.tone}`} aria-live="polite">{hint.text}</span>
        </div>
        <button className="btn primary" type="submit" disabled={!ok || save.isPending}>
          {save.isPending ? "Saving…" : mine ? "Save" : "Submit pick"}
        </button>
      </div>
      <WatchlistChoices week={week} me={me} mine={mine} earnings={earnings} onChoose={chooseWatchlist} selected={raw.trim().toUpperCase()} />
      {mine && !defaultEditing && (
        <div>
          <button type="button" className="btn small ghost" onClick={() => { setEditing(false); setRaw(""); }}>
            Keep {mine.ticker}
          </button>
        </div>
      )}
    </form>
  );
}

/** 1-tap watchlist quick-swap keycap chips. */
function WatchlistChoices({
  week,
  me,
  mine,
  earnings,
  onChoose,
  selected,
}: {
  week: Week;
  me: Participant;
  mine: Pick | null;
  earnings: Map<string, EarningsEvent>;
  onChoose: (ticker: string) => void;
  selected?: string;
}) {
  const list = useWatchlist();
  if (!list.data) return null;
  if (list.data.length === 0)
    return (
      <span className="meta">
        Stocks you <Link className="text-link" to="/research">Watch in Research</Link> show up here for a one-tap swap.
      </span>
    );
  return (
    <div className="stack" style={{ gap: 6 }}>
      <span className="micro">Quick-swap from watchlist</span>
      <div className="row-wrap" style={{ gap: 6 }}>
        {list.data.map((w) => {
          const taken = week.picks.find((p) => p.participant.id !== me.id && p.ticker === w.ticker);
          const current = mine?.ticker === w.ticker;
          const isPicked = selected === w.ticker;
          const e = earnings.get(w.ticker);
          return (
            <button
              key={w.ticker}
              type="button"
              className={`btn chip${isPicked ? " active" : ""}`}
              disabled={Boolean(taken) || current}
              title={taken ? `${taken.participant.display_name} picked ${w.ticker}` : current ? "Your current pick" : `Swap to ${w.ticker}`}
              onClick={() => onChoose(w.ticker)}
            >
              {w.ticker}
              {e ? ` · ERN ${weekdayShort(e.date)}` : ""}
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
  const label = week.data ? `Next week's picks · ${range(week.data.start_date, week.data.end_date)}` : "Next week's picks";
  if (week.isPending) return <Card label="Next week's picks"><SkeletonRows /></Card>;
  if (week.isError) return <Card label="Next week's picks"><ErrorNote error={week.error} retry={() => week.refetch()} /></Card>;
  if (!week.data) return <Card label="Next week's picks"><Empty>No week is taking picks yet.</Empty></Card>;
  const w = week.data;
  const rows = [
    ...w.picks.map((p) => ({ p: p.participant, pick: p as Pick | null })),
    ...w.missing.map((p) => ({ p, pick: null as Pick | null })),
  ].sort((a, b) => a.p.id - b.p.id);
  return (
    <Card label={label} right={<Countdown at={w.lock_at} />}>
      <div className="list">
        {rows.map(({ p, pick }) => (
          <div className="lrow compact-row" key={p.id}>
            <i className="dot" style={{ background: playerColor(p.id) }} aria-hidden />
            <div className="lrow-body">
              <span className="lrow-title">
                {p.display_name}
                {p.id === me.data?.id && <span className="meta">(You)</span>}
                {pick && <EarningsBadge e={earnings.get(pick.ticker)} />}
              </span>
              {pick && <span className="meta">Updated {when(pick.updated_at)}</span>}
            </div>
            <div className="lrow-value">
              {pick ? (
                <Link to={stockHref(pick.ticker)} className="mono strong text-link">
                  {pick.ticker}
                </Link>
              ) : w.accepting_picks ? (
                <Badge kind="neutral">No pick yet</Badge>
              ) : (
                <Badge kind="urgent">Missing</Badge>
              )}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

// ---------- live running week (broadsheet left 7 cols) ----------

const AHEAD_TAG: Record<"ahead" | "behind" | "level", [string, "good" | "warn" | "neutral"]> = {
  ahead: ["Ahead of Wheel", "good"],
  behind: ["Behind Wheel", "warn"],
  level: ["Level w/ Wheel", "neutral"],
};

function RunningNow() {
  const running = useRunningWeek();
  const current = useCurrentWeek();
  const me = useMe();
  const earnings = useWeekEarnings(running.data && !running.data.ended ? running.data.week : null);
  if (running.isPending) return <Card flat label="Live running week"><SkeletonRows /></Card>;
  if (running.isError) return <Card flat label="Live running week"><ErrorNote error={running.error} retry={() => running.refetch()} /></Card>;

  const r = running.data;
  if (!r) {
    const first = current.data;
    return (
      <Card flat label="Live running week">
        <Empty>
          {first ? `Nothing running yet. Week 1 starts ${day(first.start_date)} at the open, once picks lock.` : "Nothing running yet."}
        </Empty>
      </Card>
    );
  }

  const sorted = sortRunningPicks(r.picks);
  const wheelRet = r.wheel.status === "spun" && r.wheel.return_so_far !== null ? Number(r.wheel.return_so_far) : null;
  const latest = r.picks.map((p) => p.as_of).filter((t): t is string => Boolean(t)).sort().at(-1);
  const anyLive = r.picks.some((p) => p.source === "live");

  const barData = sorted.map((p) => {
    const stand = r.started && r.wheel.status === "spun" ? aheadOf(p.return_pct, r.wheel.return_so_far) : null;
    const earn = earnings.get(p.ticker);
    return {
      key: String(p.participant.id),
      label: p.participant.display_name,
      ticker: p.ticker,
      color: playerColor(p.participant.id),
      value: p.return_pct === null ? null : Number(p.return_pct),
      href: stockHref(p.ticker),
      isMe: p.participant.id === me.data?.id,
      meta: p.start_price ? (
        <span className="mono">{price(p.start_price)} → {price(p.latest_price)}</span>
      ) : p.latest_price ? (
        <>Now <span className="mono">{price(p.latest_price)}</span> · start price after the close</>
      ) : (
        "Start price after the first close"
      ),
      badges: (
        <>
          <EarningsBadge e={earn} />
          {stand && <Badge kind={AHEAD_TAG[stand][1]}>{AHEAD_TAG[stand][0]}</Badge>}
        </>
      ),
    };
  });

  return (
    <Card
      flat
      label={`Live race · Week ${r.week.id} (${range(r.week.start_date, r.week.end_date)})`}
      right={
        latest ? (
          <span className="meta mono">
            {anyLive ? `Live ${when(latest)}` : `Close ${when(latest)}`}
          </span>
        ) : null
      }
    >
      <LiveBars data={barData} wheelValue={wheelRet} />

      {r.missing.length > 0 && (
        <div className="list" style={{ marginTop: 4 }}>
          {r.missing.map((p) => (
            <div className="lrow" key={p.id}>
              <Avatar p={p} />
              <div className="lrow-body">
                <span className="lrow-title">{p.display_name}</span>
                <span className="meta">Missed: counts as the week's worst return</span>
              </div>
              <div className="lrow-value">
                <Badge kind="urgent">Missing</Badge>
              </div>
            </div>
          ))}
        </div>
      )}

      <WheelBenchmarkRow w={r.wheel} />

      {latest && (
        <p className="meta" style={{ margin: "12px 0 0" }}>
          {anyLive
            ? `Live as of ${when(latest)} ET`
            : `As of the close ${when(latest)} · live prices update every 15 min in market hours`}
          {r.ended ? " · provisional until results are final" : ""}
        </p>
      )}

      {r.wildcard.rule && (
        <>
          <Rule kind="dashed" />
          <WildcardRunning r={r} meId={me.data?.id} />
        </>
      )}
    </Card>
  );
}

// ---------- the Wildcard quick panel (open week) ----------

function WildcardOpenCard() {
  const current = useCurrentWeek();
  const me = useMe();
  const open = current.data?.accepting_picks && current.data.wildcard.rule ? current.data : null;
  if (!open || !me.data) return null;
  return (
    <Card
      label={`${WILDCARD_NAME} · ${range(open.start_date, open.end_date)}`}
      right={<StatusBadge status={open.wildcard.status} />}
    >
      <WildcardOpen week={open} me={me.data} />
      <p className="meta" style={{ margin: "12px 0 0" }}>
        Optional side game · never part of Standings.{" "}
        <Link className="text-link" to="/wildcard">Season table →</Link>
      </p>
    </Card>
  );
}

function RuleQuote({ label, note }: { label: string; note: string }) {
  return (
    <div className="stack" style={{ gap: 4 }}>
      <span className="micro">This week's rule</span>
      <blockquote className="wc-quote">“{label}”</blockquote>
      <span className="meta">{note}</span>
    </div>
  );
}

function WildcardOpen({
  week,
  me,
  defaultEditing = false,
  onSaved,
}: {
  week: Week;
  me: Participant;
  defaultEditing?: boolean;
  onSaved?: () => void;
}) {
  const w = week.wildcard;
  const mine = w.picks.find((p) => p.participant.id === me.id) ?? null;
  const hasRegular = week.picks.some((p) => p.participant.id === me.id);
  const others = w.picks.filter((p) => p.participant.id !== me.id);
  return (
    <div className="stack" style={{ gap: 14 }}>
      <RuleQuote
        label={w.rule!.label}
        note={`Pick one stock that fits and wager 0–5 points. Locks ${whenLong(week.lock_at)}.`}
      />
      {hasRegular ? (
        <WildcardForm week={week} me={me} mine={mine} defaultEditing={defaultEditing} onSaved={onSaved} />
      ) : (
        <p className="meta" style={{ margin: 0 }}>
          {mine ? `Your Wildcard is ${mine.ticker} (${wagerText(mine.wager).toLowerCase()}). ` : ""}
          Make your regular pick first, then you can {mine ? "change" : "enter"} the Wildcard.
        </p>
      )}
      {others.length > 0 ? (
        <div className="stack" style={{ gap: 6 }}>
          <span className="micro">Everyone's Wildcards</span>
          <WildcardPickRows picks={w.picks} meId={me.id} />
        </div>
      ) : (
        <span className="meta">Nobody else has a Wildcard in yet.</span>
      )}
    </div>
  );
}

function useWildcardCheck(raw: string) {
  const [state, setState] = useState<{ ticker: string; check: WildcardCheck | null; error: unknown; busy: boolean }>({
    ticker: "",
    check: null,
    error: null,
    busy: false,
  });
  useEffect(() => {
    const t = raw.trim().toUpperCase();
    if (!t) {
      setState({ ticker: "", check: null, error: null, busy: false });
      return;
    }
    setState((s) => ({ ...s, ticker: t, busy: true }));
    let live = true;
    const timer = setTimeout(async () => {
      try {
        const check = await api<WildcardCheck>(`/wildcard/check?ticker=${encodeURIComponent(t)}`);
        if (live) setState({ ticker: t, check, error: null, busy: false });
      } catch (error) {
        if (live) setState({ ticker: t, check: null, error, busy: false });
      }
    }, 400);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [raw]);
  return state;
}

function WildcardForm({
  week,
  me,
  mine,
  defaultEditing = false,
  onSaved,
}: {
  week: Week;
  me: Participant;
  mine: WildcardPick | null;
  defaultEditing?: boolean;
  onSaved?: () => void;
}) {
  const [editing, setEditing] = useState(defaultEditing || mine === null);
  const [raw, setRaw] = useState("");
  const [wager, setWager] = useState<number>(mine?.wager ?? 1);
  const [serverError, setServerError] = useState<string | null>(null);
  const check = useWildcardCheck(raw);
  const toast = useToast();
  const qc = useQueryClient();

  const save = useMutation({
    mutationFn: (body: { ticker: string; wager: number }) =>
      api<WildcardPick>(`/weeks/${week.id}/wildcard/${me.id}`, { method: "PUT", body: JSON.stringify(body) }),
    onSuccess: (pick) => {
      toast(`${WILDCARD_NAME} saved: ${pick.ticker}, ${wagerText(pick.wager).toLowerCase()}`);
      setEditing(false);
      setRaw("");
      qc.invalidateQueries({ queryKey: ["weeks"] });
      qc.invalidateQueries({ queryKey: ["wildcard"] });
      onSaved?.();
    },
    onError: (err) => {
      setServerError(wildcardError(err));
      if (err instanceof ApiError && err.code === "pick_locked") qc.invalidateQueries({ queryKey: ["weeks"] });
    },
  });

  useEffect(() => {
    setServerError(null);
  }, [raw, wager]);

  if (!editing && mine) {
    return (
      <div className="row-wrap" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <div className="stack" style={{ gap: 2 }}>
          <span className="micro">Your Wildcard</span>
          <span className="hero-num">{mine.ticker}</span>
          <span className="meta">
            {wagerText(mine.wager)} · {stakeText(mine.wager)}
          </span>
          <span className="meta">
            {[seenText(mine), `Saved ${when(mine.updated_at)}`].filter(Boolean).join(" · ")}
          </span>
        </div>
        <button type="button" className="btn small" onClick={() => { setWager(mine.wager); setEditing(true); }}>
          Change
        </button>
      </div>
    );
  }

  const typed = raw.trim().toUpperCase();
  const ticker = typed || mine?.ticker || "";
  const fresh = check.ticker === typed && !check.busy;
  const taken = fresh && check.check?.taken_by && check.check.taken_by.id !== me.id ? check.check.taken_by : null;
  const ok = typed ? fresh && Boolean(check.check?.fits) && !taken : Boolean(mine) && wager !== mine?.wager;
  let hint: { text: string; tone: "" | "good" | "bad" } = {
    text: mine ? `Leave blank to keep ${mine.ticker} and change only the wager.` : "Type a ticker to check it against the rule.",
    tone: "",
  };
  if (serverError) hint = { text: serverError, tone: "bad" };
  else if (typed && check.busy) hint = { text: "Checking…", tone: "" };
  else if (typed && check.error) hint = { text: wildcardError(check.error), tone: "bad" };
  else if (taken) hint = { text: `${typed} is already ${taken.display_name}'s Wildcard. Pick another.`, tone: "bad" };
  else if (typed && check.check?.fits) hint = { text: ["Fits the rule", seenText(check.check)].filter(Boolean).join(" · "), tone: "good" };
  else if (typed && check.check) hint = { text: check.check.reason ?? "Doesn't fit the rule.", tone: "bad" };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ok) save.mutate({ ticker, wager });
  };

  return (
    <form onSubmit={submit} className="stack" style={{ gap: 12 }}>
      <span className="micro">Your Wildcard{mine ? ` · now ${mine.ticker}, ${wagerText(mine.wager).toLowerCase()}` : ""}</span>
      <div className="field">
        <label className="sr-only" htmlFor="wildcard-ticker">Wildcard ticker</label>
        <input
          id="wildcard-ticker"
          className="input"
          placeholder={mine ? mine.ticker : "Ticker that fits the rule"}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          value={raw}
          maxLength={12}
          onChange={(e) => setRaw(e.target.value.toUpperCase())}
          aria-describedby="wildcard-hint"
        />
        <span id="wildcard-hint" className={`hint ${hint.tone}`} aria-live="polite">{hint.text}</span>
      </div>
      <div className="stack" style={{ gap: 6 }}>
        <span className="micro" id="wager-label">Wager (0–5)</span>
        <Tabs
          segmented
          label="Wager"
          value={String(wager)}
          onChange={(v) => setWager(Number(v))}
          options={WAGERS.map((n) => ({ value: String(n), label: String(n) }))}
        />
        <span className="meta">{stakeText(wager)}.</span>
      </div>
      <div className="row-wrap">
        <button className="btn primary" type="submit" disabled={!ok || save.isPending}>
          {save.isPending ? "Saving…" : mine ? "Save" : "Enter Wildcard"}
        </button>
        {mine && !defaultEditing && (
          <button type="button" className="btn small ghost" onClick={() => { setEditing(false); setRaw(""); setWager(mine.wager); }}>
            Keep {mine.ticker}
          </button>
        )}
      </div>
    </form>
  );
}

function WildcardRunning({ r, meId }: { r: RunningWeek; meId: number | undefined }) {
  const w = r.wildcard;
  const scored = w.status === "scored";
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row-wrap" style={{ justifyContent: "space-between" }}>
        <span className="micro">{WILDCARD_NAME} · “{w.rule!.label}”</span>
        <Link className="meta text-link" to="/wildcard">Season table →</Link>
      </div>
      {w.picks.length === 0 ? (
        <span className="meta">Nobody entered this week's Wildcard.</span>
      ) : (
        <>
          <WildcardPlaceRows picks={w.picks} scored={scored} notEntered={r.missing.map((p) => p.id)} meId={meId} />
          {!scored && r.started && (
            <span className="meta">Places so far, by return{r.ended ? "; provisional until results are final" : ""}.</span>
          )}
        </>
      )}
    </div>
  );
}
