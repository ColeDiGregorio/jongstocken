// Display formatting only: numbers come from the API, never recomputed here.

const MINUS = "−";
const ET = "America/New_York";

const num = (v: string | number | null | undefined): number | null => {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
};

/** Round half away from zero to `places` decimals (like the backend's ROUND_HALF_UP). */
const round = (n: number, places: number) => {
  const f = 10 ** places;
  return (Math.sign(n) * Math.round(Math.abs(n) * f + 1e-9)) / f || 0;
};

/** A return fraction ("0.0342") as "+3.42%" / "−1.07%" / "0.00%". */
export function pct(v: string | number | null | undefined): string {
  const n = num(v);
  if (n === null) return "—";
  const p = round(n * 100, 2);
  if (p === 0) return "0.00%";
  return `${p > 0 ? "+" : MINUS}${Math.abs(p).toFixed(2)}%`;
}

/** -1, 0 or 1 after rounding to what pct() shows. */
export function sign(v: string | number | null | undefined): number {
  const n = num(v);
  if (n === null) return 0;
  return Math.sign(round(n * 100, 2)) || 0;
}

export function money(v: string | number | null | undefined, signed = false): string {
  const n = num(v);
  if (n === null) return "—";
  const cents = round(n, 2);
  const s = `$${Math.abs(cents).toFixed(2)}`;
  if (cents < 0) return `${MINUS}${s}`;
  return signed && cents > 0 ? `+${s}` : s;
}

export function price(v: string | number | null | undefined): string {
  const n = num(v);
  return n === null ? "—" : `$${n.toFixed(2)}`;
}

const ymd = (d: string) => {
  const [y, m, day] = d.split("-").map(Number);
  return new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, day ?? 1));
};

const fmt = (opts: Intl.DateTimeFormatOptions, tz = "UTC") =>
  new Intl.DateTimeFormat("en-US", { ...opts, timeZone: tz });

/** "2026-12-08" → "Tue Dec 8". */
export const day = (d: string) => fmt({ weekday: "short", month: "short", day: "numeric" }).format(ymd(d));

/** "Dec 8 – 14" or "Dec 29 – Jan 4". */
export function range(start: string, end: string): string {
  const a = ymd(start);
  const b = ymd(end);
  const md = fmt({ month: "short", day: "numeric" });
  const sameMonth = a.getUTCMonth() === b.getUTCMonth();
  return `${md.format(a)} – ${sameMonth ? b.getUTCDate() : md.format(b)}`;
}

/** "2026-12" → "December 2026". */
export const monthName = (key: string) => fmt({ month: "long", year: "numeric" }).format(ymd(`${key}-01`));

/** An instant as "2:15 PM" (today) or "Thu 2:15 PM", in New York time. */
export function when(iso: string, now = new Date()): string {
  const t = new Date(iso);
  const dayKey = fmt({ year: "numeric", month: "numeric", day: "numeric" }, ET);
  const time = fmt({ hour: "numeric", minute: "2-digit" }, ET).format(t);
  if (dayKey.format(t) === dayKey.format(now)) return time;
  return `${fmt({ weekday: "short" }, ET).format(t)} ${time}`;
}

/** "Mon Dec 7, 4:00 PM ET". */
export const whenLong = (iso: string) =>
  `${fmt({ weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }, ET).format(new Date(iso))} ET`;

/** Time left until `iso`: "2d 4h", "3h 12m", "12m", or null once passed. */
export function countdown(iso: string, now = new Date()): string | null {
  const ms = new Date(iso).getTime() - now.getTime();
  if (ms <= 0) return null;
  const mins = Math.floor(ms / 60_000);
  const d = Math.floor(mins / 1440);
  const h = Math.floor((mins % 1440) / 60);
  const m = mins % 60;
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${Math.max(m, 1)}m`;
}

export const ERROR_MESSAGES: Record<string, string> = {
  pick_locked: "Picks for this week are locked.",
  ticker_not_allowed: "That isn't an allowed US stock (no ETFs, funds or OTC), or we couldn't find it.",
  invalid_ticker: "That doesn't look like a ticker.",
  ticker_taken: "Someone already picked that stock this week. Pick another.",
  ticker_unknown: "We couldn't find that ticker.",
  unknown_player: "Your sign-in isn't linked to a player. Ask Cole.",
  not_signed_in: "Your sign-in expired. Reload the page.",
  signed_out: "Your sign-in expired. Reload the page.",
  invalid_access_token: "Your sign-in expired. Reload the page.",
  position_not_frozen: "That stock is still trading, so it can't be rolled over.",
  rollover_conflict: "That position just changed. Reload and try again.",
  network: "Couldn't reach the server. Check your connection.",
  week_not_found: "There's no such week.",
  participant_not_found: "There's no such player.",
  week_not_final: "Results come after the week's last close.",
  prices_pending: "Waiting for the latest prices. Check back after 6 PM ET.",
  research_not_configured: "Research isn't set up yet: the server needs a Finnhub key.",
  research_busy: "Research is busy right now. Try again in a minute.",
  research_unavailable: "Finnhub didn't answer. Try again in a few minutes.",
  unknown_ticker: "We couldn't find that stock.",
  watchlist_full: "Your watchlist holds 25 stocks. Remove one to add another.",
  invalid_range: "That date range is too long.",
  wildcard_not_drawn: "This week's Wildcard rule hasn't been drawn yet. Check back soon.",
  regular_pick_required: "Make your regular pick first.",
  invalid_wager: "Wager a whole number of points from 0 to 5.",
  wildcard_unverifiable: "Finnhub has no company profile for that stock, so it can't be checked. Pick another.",
  wildcard_check_unavailable: "The stock can't be checked right now. Try again in a minute.",
  not_your_pick: "You can only change your own pick.",
  invalid_season: "There's no such season.",
};

export const errorMessage = (code: string | undefined) =>
  (code && ERROR_MESSAGES[code]) || "Something went wrong. Try again in a minute.";

// ---- Research section (display only) ----

/** Big dollar amounts: "$5.04T", "$812.30B", "$45.20M", "$950.00". */
export function bigMoney(v: string | number | null | undefined): string {
  const n = num(v);
  if (n === null) return "—";
  const abs = Math.abs(n);
  const [div, unit] = abs >= 1e12 ? [1e12, "T"] : abs >= 1e9 ? [1e9, "B"] : abs >= 1e6 ? [1e6, "M"] : [1, ""];
  return `${n < 0 ? MINUS : ""}$${(abs / div).toFixed(2)}${unit}`;
}

/** Share counts: "46.4M", "1.2K", "950". */
export function compact(v: string | number | null | undefined): string {
  const n = num(v);
  if (n === null) return "—";
  const abs = Math.abs(n);
  const [div, unit] = abs >= 1e9 ? [1e9, "B"] : abs >= 1e6 ? [1e6, "M"] : abs >= 1e3 ? [1e3, "K"] : [1, ""];
  const s = unit ? (abs / div).toFixed(1) : String(Math.round(abs));
  return `${n < 0 ? MINUS : ""}${s}${unit}`;
}

/** A fraction as an unsigned percent ("0.003131" → "0.31%"), for yields and margins. */
export function plainPct(v: string | number | null | undefined): string {
  const n = num(v);
  if (n === null) return "—";
  const p = round(n * 100, 2);
  return `${p < 0 ? MINUS : ""}${Math.abs(p).toFixed(2)}%`;
}

/** A plain number with fixed decimals and a real minus: P/E, beta, EPS. */
export function fixed(v: string | number | null | undefined, places = 2): string {
  const n = num(v);
  if (n === null) return "—";
  const r = round(n, places);
  return `${r < 0 ? MINUS : ""}${Math.abs(r).toFixed(places)}`;
}

/** A signed whole number with thousands separators: "+1,200", "−55,000". */
export function signedInt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  const s = Math.abs(v).toLocaleString("en-US");
  return v > 0 ? `+${s}` : v < 0 ? `${MINUS}${s}` : "0";
}

/** "2026-12-08" → "Dec 8, 2026". */
export const dateLong = (d: string) => fmt({ month: "short", day: "numeric", year: "numeric" }).format(ymd(d));
