// The Wildcard's pieces, shared by This week, Week detail and the Wildcard page
// (context/WILDCARD_PLAN.md WC3). Built from the design system: no colors of its own.
import type { RunningWildcardPick, WildcardPick, WildcardWeek } from "../api/types";
import { bigMoney, pct, price, when } from "../lib/format";
import { stockHref } from "../lib/research";
import { ORDINAL, STATUS_BADGE, WHY_NOT, placesSoFar, signedPoints, wagerText } from "../lib/wildcard";
import { Badge, Monogram, Return, Row } from "./ui";

export function StatusBadge({ status }: { status: WildcardWeek["status"] }) {
  const [text, kind] = STATUS_BADGE[status];
  return <Badge kind={kind}>{text}</Badge>;
}

/** What Finnhub said, for a sector or market-cap rule: "Technology · $3.20T". */
export function seenText(p: Pick<WildcardPick, "seen">): string | null {
  if (!p.seen) return null;
  return [p.seen.industry, p.seen.market_cap !== null ? bigMoney(p.seen.market_cap) : null].filter(Boolean).join(" · ") || null;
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
            title={<>{p.ticker} <span className="meta" style={{ fontWeight: 400 }}>{p.participant.display_name}{p.participant.id === meId ? " (You)" : ""}</span></>}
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
            lead={<><span className="rank">{pl ?? "–"}</span><Monogram ticker={p.ticker} /></>}
            title={<>{p.ticker} <span className="meta" style={{ fontWeight: 400 }}>{p.participant.display_name}{p.participant.id === meId ? " (You)" : ""}</span>{out && <Badge kind="neutral">Not entered</Badge>}</>}
            meta={[wagerText(p.wager), why ?? prices].filter(Boolean).join(" · ")}
            value={
              scored ? (
                <span className={p.points && p.points > 0 ? "gain" : p.points && p.points < 0 ? "loss" : undefined}>{signedPoints(p.points)}</span>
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
