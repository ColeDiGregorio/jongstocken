// The Wheel's pieces, shared by This week, Standings, History and Portfolios
// (context/WHEEL_PLAN.md W3). Built from the design system; its one color is --wheel.
import type { VsWheel, WheelWeek } from "../api/types";
import { price, whenLong } from "../lib/format";
import { stockHref } from "../lib/research";
import { VS_TEXT, WHEEL_NAME, poolText } from "../lib/wheel";
import { Badge, Return, Row } from "./ui";

/** A wheel: rim, hub and spokes. */
const wheelIcon = (
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden>
    <circle cx="12" cy="12" r="8.5" />
    <circle cx="12" cy="12" r="2" />
    <path d="M12 3.5V10M12 14v6.5M3.5 12H10M14 12h6.5M6 6l4.6 4.6M13.4 13.4 18 18M18 6l-4.6 4.6M10.6 13.4 6 18" />
  </svg>
);

/** The Wheel's avatar: its icon on --wheel, where a player has their initial. */
export const WheelAvatar = () => (
  <span className="avatar wheel" aria-hidden>
    {wheelIcon}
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
