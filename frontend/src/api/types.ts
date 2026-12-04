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
}

export interface WeeklyStandings {
  week: WeekSummary;
  void: boolean;
  winners: Participant[];
  missed: Participant[];
  results: WeeklyResult[];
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
