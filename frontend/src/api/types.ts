// Response shapes of /api/v1 (backend/app/api/*.py). Decimals arrive as strings.

export type Dec = string;

export interface Participant {
  id: number;
  name: string;
  display_name: string;
}

export interface Pick {
  participant: Participant;
  ticker: string;
  submitted_at: string;
  updated_at: string;
}

export interface WeekSummary {
  id: number;
  start_date: string;
  end_date: string;
  lock_at: string;
  month_key: string;
  status: "open" | "locked" | "final" | "void" | string;
}

export interface Week extends WeekSummary {
  picks_open_at: string;
  accepting_picks: boolean;
  picks: Pick[];
  missing: Participant[];
  wheel: WheelWeek;
  wildcard: WildcardWeek;
}

// ---- The Wildcard: an optional side game (context/WILDCARD_PLAN.md). Never in Standings. ----

export type WildcardKind = "ticker_starts" | "ticker_length" | "sector" | "market_cap";

export interface WildcardRule {
  kind: WildcardKind;
  label: string; // "Four-letter tickers"
  params: Record<string, string | number>;
  drawn_at: string;
}

/** What Finnhub said when a stock was checked (sector and market-cap rules). */
export interface WildcardSeen {
  industry: string | null;
  market_cap: Dec | null; // dollars
  as_of: string | null;
}

export interface WildcardPick {
  participant: Participant;
  ticker: string;
  wager: number;
  seen: WildcardSeen | null;
  submitted_at: string;
  updated_at: string;
  entered: boolean | null; // null until the week is final
  why_not: "missed_regular_pick" | "stopped_before_week" | null;
  start_price: Dec | null;
  end_price: Dec | null;
  return_pct: Dec | null;
  place: number | null;
  points: number | null; // once scored
}

export type WildcardStatus = "not_drawn" | "open" | "running" | "scoring" | "scored";

export interface WildcardWeek {
  status: WildcardStatus;
  rule: WildcardRule | null;
  picks: WildcardPick[];
}

export interface RunningWildcardPick extends WildcardPick {
  latest_price: Dec | null;
  return_so_far: Dec | null; // provisional
  as_of: string | null;
  source: "live" | "close" | null;
}

export interface RunningWildcard extends WildcardWeek {
  picks: RunningWildcardPick[];
}

export interface WildcardCheck {
  week: WeekSummary;
  rule: WildcardRule;
  ticker: string;
  fits: boolean;
  reason: string | null; // why not, with what was seen
  seen: WildcardSeen | null;
  taken_by: Participant | null;
}

export interface WildcardSeasonRow {
  participant: Participant;
  rank: number;
  points: number;
  entries: number;
  wins: number;
  wagered: number;
}

export interface RegularSeasonRow {
  participant: Participant;
  rank: number;
  points: number;
  wins: number;
  weeks: number;
}

export interface WildcardSeason {
  year: number;
  seasons: number[];
  wildcard: WildcardSeasonRow[];
  regular: RegularSeasonRow[];
  weeks: {
    week: WeekSummary;
    rule: string | null;
    wildcard_status: "not_drawn" | "scoring" | "scored";
    players: {
      participant: Participant;
      regular_points: number | null;
      wildcard_points: number | null;
      wager: number | null;
      entered: boolean;
    }[];
  }[];
  pending: WeekSummary[];
}

// ---- The Wheel: a random-stock benchmark (context/WHEEL_PLAN.md). Never wins or ranks. ----

export type VsWheel = "beat" | "lost" | "tied";

export interface WheelWeek {
  // waiting: spins at spins_at (the lock) · spun · sat_out: its stock stopped before the week ·
  // no_spin: the week went final without one
  status: "waiting" | "spun" | "sat_out" | "no_spin";
  spins_at: string;
  ticker: string | null;
  pool_size: number | null;
  spun_at: string | null;
  start_price: Dec | null; // official, once the week is final and scored
  end_price: Dec | null;
  return_pct: Dec | null;
}

export interface RunningWheel extends WheelWeek {
  latest_price: Dec | null;
  return_so_far: Dec | null; // provisional, like a running pick's return_pct
  as_of: string | null;
  source: "live" | "close" | null;
}

export interface VsRecord {
  participant: Participant;
  weeks: number;
  beat: number;
  lost: number;
  tied: number;
  sum_return: Dec;
  wheel_sum_return: Dec;
  edge: Dec; // sum_return − wheel_sum_return
}

export interface WheelScoreboard {
  scope: string; // "overall" or YYYY-MM
  weeks: WeekSummary[];
  not_compared: { week: WeekSummary; reason: "void" | "no_spin" | "sat_out" | "not_scored" }[];
  wheel_sum_return: Dec;
  weeks_any_beat: number;
  weeks_wheel_beat_all: number;
  players: VsRecord[]; // biggest edge first
}

export interface WheelHolding {
  week_id: number;
  picked_ticker: string;
  status: "held" | "cash";
  holding: Leg;
  cost: Dec;
  value: Dec;
  gain: Dec;
}

export interface WheelPortfolio {
  valued_as_of: string | null;
  dollars_in: Dec;
  value: Dec;
  gain: Dec;
  cash: Dec;
  positions: WheelHolding[]; // oldest week first
  not_yet_priced: { week_id: number; ticker: string; bought_on: string }[];
}

export interface TickerCheck {
  ticker: string;
  allowed: boolean;
  reason: string | null;
  name: string | null;
  exchange: string | null;
}

export interface LivePick {
  participant: Participant;
  ticker: string;
  start_price: Dec | null;
  latest_price: Dec | null;
  return_pct: Dec | null;
  as_of: string | null;
  source: "live" | "close" | null;
}

export interface RunningWeek {
  week: WeekSummary;
  started: boolean;
  ended: boolean;
  picks: LivePick[];
  missing: Participant[];
  wheel: RunningWheel;
  wildcard: RunningWildcard;
}

export interface WeeklyResult {
  participant: Participant;
  ticker: string | null;
  missed: boolean;
  start_price: Dec | null;
  end_price: Dec | null;
  return_pct: Dec | null;
  effective_return_pct: Dec | null;
  is_winner: boolean;
  credited_from: Participant | null;
  vs_wheel: VsWheel | null; // null: void week, or no Wheel result
}

export interface WeeklyStandings {
  week: WeekSummary;
  void: boolean;
  winners: Participant[];
  missed: Participant[];
  results: WeeklyResult[];
  wheel: WheelWeek; // a benchmark beside the results; never a winner
}

export interface Standing {
  rank: number;
  participant: Participant;
  weeks: number;
  sum_return: Dec;
  wins: number;
  picks_value: Dec;
  dollars_in: Dec;
  picks_gain: Dec;
}

export interface StandingsTable {
  weeks: WeekSummary[];
  weeks_not_final: WeekSummary[];
  valued_as_of: string | null;
  by_sum: Standing[];
  by_wins: Standing[];
  by_picks_value: Standing[];
  month?: string;
}

export interface Leg {
  ticker: string;
  bought_on: string;
  buy_price: Dec | null;
  last_trade_date: string | null;
}

export interface Position {
  week_id: number;
  participant: Participant;
  picked_ticker: string;
  status: "held" | "cash" | "rolling" | string;
  holding: Leg;
  rolling_into: Leg | null;
  rollovers: Leg[];
  cost: Dec;
  value: Dec;
  gain: Dec;
}

export interface Pending {
  week_id: number;
  participant: Participant;
  ticker: string;
  bought_on: string;
}

export interface Portfolio {
  participant: Participant | null;
  valued_as_of: string | null;
  dollars_in: Dec;
  value: Dec;
  gain: Dec;
  cash: Dec;
  positions: Position[];
  not_yet_priced: Pending[];
}

export interface Rollover {
  week_id: number;
  participant: Participant;
  sold_ticker: string;
  ticker: string;
  rolled_on: string;
  start_price: Dec | null;
}

// The Wheel page's slot machine (W4): a stock pulled just for fun, and tickers for the reels.
export interface WheelPull {
  ticker: string;
  name: string | null;
  exchange: string;
  pool_size: number;
  taken_by: Participant | null; // already picked for the week taking picks
}

export interface WheelReel {
  pool_size: number;
  tickers: string[];
}

// ---- the Kalshi section (context/KALSHI_PLAN.md) ----
// Money, prices, chances and settled values arrive as decimal strings; never recomputed here.

export type KalshiStrategy = "moneyline" | "props";
export type KalshiStatus = "upcoming" | "awaiting_result" | "won" | "lost" | "settled_partway";
export type KalshiTiming = "on_time" | "late" | "unchecked" | "imported";

export interface KalshiBet {
  id: number;
  participant: Participant;
  game: string; // "LAL@BOS"
  starts_at: string; // tipoff the trader sent, New York time
  strategy: KalshiStrategy;
  bet: string; // "Example Player (BOS) 20+ points"
  nba_player: string | null;
  market: string;
  side: "yes" | "no";
  price: string; // dollars per contract, "0.5000"
  chance: string; // the model's chance, "0.53000000"
  contracts: number;
  cost: string; // dollars, fee included
  picked_at: string;
  received_at: string;
  status: KalshiStatus;
  timing: KalshiTiming;
  settled_value: string | null; // what one YES contract settled at, 0 to 1
  payout: string | null;
  profit: string | null;
}

export interface KalshiToday {
  day: string; // today in New York, "2026-12-28"
  last_bet_received_at: string | null;
  bets: KalshiBet[]; // today's, after earlier ones still waiting on a result
}

export interface KalshiHistory {
  days: { day: string; bets: KalshiBet[] }[]; // newest first
  next_before: string;
}

export interface KalshiLine {
  bets: number; // settled bets
  won: number;
  lost: number;
  settled_partway: number;
  money_in: string;
  profit: string;
  return_on_cost: string | null; // a fraction: "0.0512" is 5.12%
  pending: number;
}

export interface KalshiRecord {
  moneyline: KalshiLine;
  props: KalshiLine;
  total: KalshiLine;
  imported: KalshiLine;
  left_out_late: number;
  left_out_unchecked: number;
  last_bet_received_at: string | null;
}
