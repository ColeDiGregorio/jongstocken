// The Wildcard's pieces, shared by Today, Week detail and the Wildcard page
// (context/WILDCARD_PLAN.md WC3; context/REDESIGN_PLAN.md §5E RD5).
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";

import { ApiError, api } from "../api/client";
import type { Participant, RunningWildcardPick, Week, WildcardCheck, WildcardPick, WildcardWeek } from "../api/types";
import { bigMoney, pct, price, when, whenLong } from "../lib/format";
import { stockHref } from "../lib/research";
import { ORDINAL, STATUS_BADGE, WAGERS, WHY_NOT, WILDCARD_NAME, placesSoFar, signedPoints, stakeText, wagerText, wildcardError } from "../lib/wildcard";
import { Badge, Countdown, Monogram, Return, Row, Tabs, useToast } from "./ui";

export function StatusBadge({ status }: { status: WildcardWeek["status"] }) {
  const [text, kind] = STATUS_BADGE[status];
  return <Badge kind={kind}>{text}</Badge>;
}

/** What Finnhub said, for a sector or market-cap rule: "Technology · $3.20T". */
export function seenText(p: Pick<WildcardPick, "seen">): string | null {
  if (!p.seen) return null;
  return [p.seen.industry, p.seen.market_cap !== null ? bigMoney(p.seen.market_cap) : null].filter(Boolean).join(" · ") || null;
}

/** Editorial rule quote block for an active Wildcard restriction. */
export function RuleQuote({ label, note }: { label: string; note: string }) {
  return (
    <div className="stack" style={{ gap: 4 }}>
      <span className="micro">This week's rule</span>
      <blockquote className="wc-quote">“{label}”</blockquote>
      <span className="meta">{note}</span>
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

/** Active open-week Wildcard entry & 0–5 keycap wager form, shared by Today and /wildcard. */
export function WildcardOpen({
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
            {[seenText(mine), `Saved ${when(mine.updated_at)}`].filter(Boolean).join(" · ")} · <Countdown at={week.lock_at} />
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

/** A week's Wildcard picks before the lock: ticker and wager, as soon as they're in. */
export function WildcardPickRows({ picks, meId }: { picks: WildcardPick[]; meId: number | undefined }) {
  return (
    <div className="list">
      {[...picks]
        .sort((a, b) => a.participant.id - b.participant.id)
        .map((p) => (
          <Row
            key={p.participant.id}
            href={stockHref(p.ticker)}
            lead={<Monogram ticker={p.ticker} />}
            title={
              <>
                <span className="mono strong">{p.ticker}</span>
                <span className="meta" style={{ fontWeight: 400 }}>
                  {p.participant.display_name}{p.participant.id === meId ? " (You)" : ""}
                </span>
              </>
            }
            meta={[seenText(p), `Changed ${when(p.updated_at)}`].filter(Boolean).join(" · ")}
            value={wagerText(p.wager)}
          />
        ))}
    </div>
  );
}

/**
 * Places in a week that's locked. Scored: the API's places and points. Before that: by return
 * so far, provisional. `notEntered` are players whose regular pick is missing.
 */
export function WildcardPlaceRows({ picks, scored, notEntered = [], meId }: {
  picks: (WildcardPick | RunningWildcardPick)[];
  scored: boolean;
  notEntered?: number[];
  meId: number | undefined;
}) {
  const live = picks.filter((p) => !notEntered.includes(p.participant.id)) as RunningWildcardPick[];
  const soFar = scored ? new Map<number, number>() : placesSoFar(live.filter((p) => "return_so_far" in p));
  const place = (p: WildcardPick) => (scored ? p.place : soFar.get(p.participant.id) ?? null);
  const rows = [...picks].sort(
    (a, b) => (place(a) ?? 99) - (place(b) ?? 99) || a.participant.id - b.participant.id,
  );
  return (
    <div className="list">
      {rows.map((p) => {
        const out = scored ? p.entered === false : notEntered.includes(p.participant.id);
        const why = scored && p.why_not ? WHY_NOT[p.why_not] : out ? WHY_NOT.missed_regular_pick : null;
        const ret = "return_so_far" in p ? (p as RunningWildcardPick).return_so_far : null;
        const pl = place(p);
        const prices = scored
          ? p.start_price && p.end_price ? `${price(p.start_price)} open → ${price(p.end_price)} close` : null
          : "latest_price" in p && p.start_price
            ? `${price(p.start_price)} → ${price((p as RunningWildcardPick).latest_price)}`
            : null;
        return (
          <Row
            key={p.participant.id}
            href={stockHref(p.ticker)}
            lead={<><span className="rank mono">{pl ?? "–"}</span><Monogram ticker={p.ticker} /></>}
            title={
              <>
                <span className="mono strong">{p.ticker}</span>
                <span className="meta" style={{ fontWeight: 400 }}>
                  {p.participant.display_name}{p.participant.id === meId ? " (You)" : ""}
                </span>
                {out && <Badge kind="neutral">Not entered</Badge>}
              </>
            }
            meta={[wagerText(p.wager), why ?? prices].filter(Boolean).join(" · ")}
            value={
              scored ? (
                <span className={`mono strong ${p.points && p.points > 0 ? "gain" : p.points && p.points < 0 ? "loss" : ""}`}>
                  {signedPoints(p.points)}
                </span>
              ) : (
                <Return v={ret} />
              )
            }
            sub={
              scored
                ? out ? "not entered" : [pl ? ORDINAL(pl) : null, pct(p.return_pct)].filter(Boolean).join(" · ")
                : pl ? `${ORDINAL(pl)} so far` : undefined
            }
          />
        );
      })}
    </div>
  );
}
