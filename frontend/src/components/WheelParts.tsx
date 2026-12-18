// The Wheel's pieces, shared by This week, Standings, History and Portfolios
// (context/WHEEL_PLAN.md W3). Built from the design system; its one color is --wheel.
import { Link } from "react-router";

import type { RunningWheel, VsWheel, WheelWeek } from "../api/types";
import { price, when, whenLong } from "../lib/format";
import { stockHref } from "../lib/research";
import { VS_TEXT, WHEEL_NAME, poolText } from "../lib/wheel";
import { Badge, Icons, Return, Row } from "./ui";

/** The Wheel's avatar: its icon on --wheel, where a player has their initial. */
export const WheelAvatar = () => (
  <span className="avatar wheel" aria-hidden>
    {Icons.wheel}
  </span>
);

/** A small dashed tick in --wheel, for legends and reference lines. */
export const WheelTick = () => <i className="wheel-tick" aria-hidden />;

/** "Lost to the Wheel" is the one that gets a tag; beat and tied read as text. */
export const LostBadge = ({ v }: { v: VsWheel | null }) => (v === "lost" ? <Badge kind="warn">{VS_TEXT.lost}</Badge> : null);

/** What the Wheel did in a week that isn't running any more (or hasn't started). */
export function wheelWeekMeta(w: WheelWeek): string {
  switch (w.status) {
    case "waiting":
      return `Spins when picks lock, ${whenLong(w.spins_at)}`;
    case "no_spin":
      return `Didn't spin this week, so nobody has a result against it`;
    case "sat_out":
      return `${w.ticker ?? "Its stock"} stopped trading before the week started: no result`;
    case "spun":
      return w.return_pct !== null
        ? `${price(w.start_price)} open → ${price(w.end_price)} close · ${poolText(w.pool_size)}`
        : `Landed on ${poolText(w.pool_size)} · its result comes once the week is final and priced`;
  }
}

/** The Wheel's row in a week's results: a benchmark beside them, never ranked. */
export function WheelRow({ w }: { w: WheelWeek }) {
  const landed = w.ticker !== null && w.status === "spun";
  return (
    <Row
      href={landed ? stockHref(w.ticker!) : undefined}
      lead={<WheelAvatar />}
      title={
        <>
          {landed ? w.ticker : WHEEL_NAME}
          {landed && <span className="meta" style={{ fontWeight: 400 }}>{WHEEL_NAME}</span>}
          {w.status === "no_spin" && <Badge kind="neutral">No spin</Badge>}
          {w.status === "sat_out" && <Badge kind="neutral">Sat out</Badge>}
        </>
      }
      meta={wheelWeekMeta(w)}
      value={landed && w.return_pct !== null ? <Return v={w.return_pct} /> : undefined}
    />
  );
}

/** The meta words for a player's result against the Wheel ("Beat the Wheel"). */
export const vsWords = (v: VsWheel | null) => (v === null ? null : v === "lost" ? null : VS_TEXT[v]);

/** Quiet dashed benchmark row for Today's live race (links to /research/:ticker, never /wheel). */
export function WheelBenchmarkRow({ w }: { w: RunningWheel }) {
  const spun = w.status === "spun" && Boolean(w.ticker);
  const priceText = w.latest_price
    ? `(${price(w.latest_price)})`
    : w.start_price
      ? `(${price(w.start_price)})`
      : null;

  const content = (
    <>
      <div className="wheel-bench-main">
        <WheelTick />
        <span className="meta strong" style={{ color: "var(--text)" }}>{WHEEL_NAME}</span>
        {spun ? (
          <>
            <span className="meta">·</span>
            <span className="mono strong">{w.ticker}</span>
            {priceText && <span className="mono meta">{priceText}</span>}
          </>
        ) : (
          <span className="meta">
            · {w.status === "waiting" ? "Spinning after lock…" : w.status === "sat_out" ? "Sat out" : "No spin"}
          </span>
        )}
      </div>
      <div className="wheel-bench-val">
        {spun && w.return_so_far !== null ? (
          <Return v={w.return_so_far} strong />
        ) : spun && w.spun_at ? (
          <span className="meta">Landed {when(w.spun_at)}</span>
        ) : null}
      </div>
    </>
  );

  return spun ? (
    <Link to={stockHref(w.ticker!)} className="wheel-bench">
      {content}
    </Link>
  ) : (
    <div className="wheel-bench">{content}</div>
  );
}
