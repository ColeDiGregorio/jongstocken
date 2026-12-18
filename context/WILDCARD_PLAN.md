# The Wildcard — Build Plan v1

2026-12-17 · @Cole · Status: **Plan approved by Cole 2026-12-18 (WC-D1–WC-D21).** Revision 2 made the Wildcard an add-on to the game, not a change to it. WC1–WC3 done and merged (PRs #33–#35); deployed 2026-12-18.

**The Wildcard is an optional side game each week, beside the game we have now.** The site draws a random restriction (for example "Technology stocks only" or "Four-letter tickers"); each player may pick one stock that fits it and wager 0–5 points. It keeps its own points and its own leaderboard, on its own page, like the Wheel. The weekly pick, its results and Standings work exactly as today.

**What doesn't change:** regular picks, the lock, the missed-pick penalty, weekly winners, the three Standings metrics and the Standings page, personal and Shared portfolios, the Wheel, and finalize. `week_results` are byte-for-byte what they'd be without the Wildcard, and the game runs the same with the Wildcard broken, off or without a Finnhub key.

## Phase status

| # | Phase | Status |
| --- | --- | --- |
| WC1 | Backend core: tables, rule draw, Wildcard scoring job, points | Done (merged by Cole 2026-12-18; PR #33) |
| WC2 | API: Wildcard picks, week views, Wildcard season table | Done (merged by Cole 2026-12-18; PR #34) |
| WC3 | Frontend: Wildcard card, Wildcard page, Rules | Done (merged by Cole 2026-12-18; PR #35) |

Same workflow as the game: one phase at a time, each on its own branch, with a CHANGELOG entry and manual test steps, then stop for Cole's confirmation.

## The rules

**The Wildcard.** Each week the site draws a restriction. Each player may pick one stock that meets it and wager a whole number of points from 0 to 5. Places are by return over the same week as the regular picks (first open to last close, splits applied).

| Place | Points |
| --- | --- |
| 1st | +wager (doubles it) |
| Between 1st and last | 0 (wager back) |
| Last | −wager |
| No Wildcard pick | 0 (not entered) |

Wagering 5 means you can gain 5, break even, or lose 5.

**Regular points (a read-out, not a rule change).** For the Wildcard page's season view, each finalized week's regular result is also shown as points by place (+5 / +3 / +1, a missed pick 0), computed from the stored `week_results`. These points never appear on Standings, never decide a winner and are never added to Wildcard points (WC-D16).

## Decisions

WC-D2–WC-D8, WC-D10, WC-D11 and WC-D13 confirmed by Cole 2026-12-17; the rest (marked **revised** or **new**) confirmed 2026-12-18. WC-D17–WC-D21 answer revision 2's open questions (Cole took the recommendations).

| # | Decision | Why |
| --- | --- | --- |
| WC-D1 | **Revised.** **Standings stays exactly as it is.** The Wildcard gets its own page (`/wildcard`) with its season leaderboard; Standings gets at most a link to it. Was: season points as the headline ranking on Standings. | Cole 2026-12-18: the game we have stays; the Wildcard is an add-on. |
| WC-D2 | **A season is a calendar year**, by the year the week ends in (`month_key[:4]`). Weeks already final in 2026 show Regular points from their stored `week_results` (no Wildcard those weeks). 2027 starts fresh. | Points are derived, so the first weeks count at no cost. |
| WC-D3 | **Regular points by place** on effective return among submitted picks: +5 / +3 / +1. **A missed pick scores 0.** A void week gives no points. Shown on the Wildcard page only (WC-D1, WC-D16). | Keeps "missed pick = a loss": missing is worse than finishing 3rd. |
| WC-D4 | **Wildcard places among entrants only:** 1st +wager, last −wager, anyone between 0. With 2 entrants: 1st +wager, 2nd −wager. With 1 entrant: 0. No pick = not entered = 0. A wager of 0 still enters and takes a place (WC-D20). Wager and stock are editable until the lock, same window as regular picks. | Not entering can't cost points; the last-place loss keeps the risk real with fewer entrants. |
| WC-D5 | **Ties share the higher place** (1, 1, 3 ranking). Regular tie for 1st → 5, 5, 1. Wildcard tie for 1st → both +wager, the other is 3rd and loses; everyone tied → everyone 1st. Points stay whole numbers. | Same as today's "ties share the win". |
| WC-D6 | **Wildcard picks are unique among Wildcards:** a stock another player took for the Wildcard must be picked again (`ticker_taken`). A Wildcard may be the same stock as any regular pick. | Narrow restrictions (e.g. Tech only) can force overlap with regular picks. |
| WC-D7 | **Points only, no money:** Wildcard picks are not in personal or Shared portfolios, the Wheel, or the Standings metrics. Their prices are needed only for the week they run. | The $1-per-pick money stays one pick a week each. |
| WC-D8 | **Restriction kinds:** ticker letters / length (no outside data), sector (Finnhub industry groups), market-cap bands (Finnhub). "European companies" and "founded before 1980" are dropped. | Cole's choice of kinds; founding year isn't in any free data source. |
| WC-D9 | **Revised.** **Finnhub checks a Wildcard pick for sector and market-cap rules only**, when it's submitted (the company profile, through Research's cache). Ticker rules never call Finnhub. What it saw (industry, market cap, when) is saved with the pick, so an accepted pick never flips later. Finnhub down → 503, try again; no profile → `wildcard_unverifiable`, pick another. **The game core still never reads Finnhub; only the Wildcard does.** Tiingo stays the only price source. | Keeps the "Finnhub is Research-only" boundary for the game itself. |
| WC-D10 | **Wildcard stock and wager are visible as soon as submitted,** like regular picks, and editable until the lock (WC-D21). | Seeing a big wager and reacting to it is part of the strategy. |
| WC-D11 | **Season ties share a rank.** The Wildcard table shows Wildcard points, entries, wins (1st places) and net wagered beside the total. | Same as today's standings. |
| WC-D12 | **Revised.** **The restriction is drawn by its own job, `draw_wildcard`** (hourly at :05 and on worker start), for the week taking picks, soon after it opens at the previous week's lock. The lock job doesn't call it. Draw uses `secrets.SystemRandom`, never the same kind two weeks running. Cole can re-roll by CLI only while the week is open and has no Wildcard picks. The first Wildcard is whichever week is open when WC1 is deployed. | Players get the full week to research; a bug in the draw can't stop the lock. Same pattern as `spin_wheel`. |
| WC-D13 | **A Wildcard stock that stops trading:** before the week starts → not entered (0, wager untouched) unless changed before the lock; mid-week → its last close ends its week, like a regular pick. | Same treatment as regular picks. |
| WC-D14 | **New.** **The game's finalize never waits for the Wildcard.** Wildcard returns are scored by their own job, `score_wildcard` (hourly at :15, after finalize at :00 and `score_wheel` at :10), once the game's week is final or void. A missing Wildcard price only delays the Wildcard. | Same rule as the Wheel (W-D7): the add-on can't hold up a weekly result. |
| WC-D15 | **New.** **No Finnhub key → the Wildcard draws only ticker rules** (letters, length). Prod still starts without `FINNHUB_API_KEY` and only warns, as today. If the key goes away after a sector or market-cap rule is drawn, submissions get 503 `wildcard_check_unavailable` until it's back or Cole re-rolls. | The add-on can't take the site down. |
| WC-D16 | **New.** **Wildcard points and Regular points are never added together.** The Wildcard page shows them as two tables; there is no combined total. | A Wildcard week swings 10 points (+5 to −5), more than a regular week's 4 (+5 to +1); a combined total would let the side game decide the season. (A combined total would need wagers capped at 2; Cole chose none, WC-D19.) |
| WC-D17 | **New.** **A Wildcard pick needs a regular pick first** (409 `regular_pick_required`). If a player's regular pick counts as missed at the lock (e.g. its stock stopped and wasn't changed), their Wildcard pick stays stored but isn't entered (0, wager untouched). | Keeps the main game first: the side game is only for players in the main one. |
| WC-D18 | **New.** **A void week has no Wildcard entrants** (WC-D17), so no Wildcard points; its rule is still shown. | Follows from WC-D17. |
| WC-D19 | **New.** **No combined season total anywhere** (WC-D16). Wagers stay 0–5. | Cole took the recommendation. |
| WC-D20 | **New.** **A 0-point wager still enters and takes a place**, so a player who wagers 0 and finishes last spares 2nd place the loss. | Simple, and part of the strategy. |
| WC-D21 | **New.** **Wagers stay visible and editable until the lock** (WC-D10), accepting that whoever changes last has the edge. | Seeing and reacting to wagers is the fun. |

## How it works

**The restriction catalog** (pure, `backend/app/domain/wildcard.py`). A rule is `Rule(kind, params, label)`:

| Kind | Examples | Checked with |
| --- | --- | --- |
| `ticker_starts` | Tickers starting with A | The ticker. Only letters with at least 150 active allowed stocks (count passed in from `securities`) |
| `ticker_length` | Four-letter tickers (2, 3 or 4) | The ticker; letters before a class dash count (BRK-B → 3). Same 150-stock floor |
| `sector` | Technology / Health care / Financials / Energy & utilities / Consumer / Industrials | Finnhub `finnhubIndustry`, mapped to groups by one constant, tested against recorded profiles from every group (WC1). Unknown industry → doesn't fit |
| `market_cap` | Under $2B / under $10B / over $200B | Finnhub market cap at submit time. Research caches a profile for up to 24 hours, so a cap can be a day old; the saved check is what counts, and the Rules page says so |

`draw(catalog, last_kind, finnhub_available, rng)` and `fits(rule, ticker, profile)` are pure; `profile` is `None` for ticker kinds. The service passes in the stock counts and, for sector and market-cap rules only, the Finnhub profile.

**Points** (pure, `domain/wildcard_points.py`, one swappable function each with its own tests): `wildcard_points(entrant_returns, wagers)`, `regular_points(effective_returns, missed)` and `season_table(...)` with shared ranks. Separate from `domain/standings.py`, which doesn't change.

**Stored vs computed.** The drawn rule and the Wildcard picks are facts. Wildcard returns are derived columns filled by `score_wildcard` and rebuilt by `recompute` (like `wheel_picks.return_pct`). All points are computed on request, never stored.

**Scoring** (`services/wildcard.py: score_due_weeks`, job `score_wildcard`). For every final or void week with unscored Wildcard picks: fetch any missing price for them, then `domain.scoring.pick_return` into `start_price`, `end_price`, `return_pct`. A missing price or provider error leaves the week for the next run; nothing in the game waits. `results.py: finalize_due_weeks` is not touched.

**Prices.** `price_needs` adds the running Wildcard stocks **after** the players' running picks and the Wheel, so they never take the game's requests first; they are never held afterwards. `snapshot_live` adds them for the card's "so far" numbers. Cost: at most 3 more tickers per running week on Tiingo; one Finnhub profile call per sector or market-cap submission (cached 24 hours). Both well inside their caps.

**No rule yet.** If `draw_wildcard` hasn't run (worker down), Wildcard submissions get 409 `wildcard_not_drawn` and the card says the rule is coming.

## Phase WC1 — Backend core

**Build**

- Migration `0008` + `db/models.py` (core, Cole reviews):
  - `wildcard_rules`: week_id PK → weeks, kind, params (JSON), label, drawn_at.
  - `wildcard_picks`: id, week_id, participant_id, security_id, wager (CHECK 0–5), check (JSON: what Finnhub said, or null for ticker rules), submitted_at, updated_at, start_price, end_price, return_pct (derived, NULL until scored). Unique (week, participant) and (week, security).
  - `wildcard_pick_history`: every stock or wager change before the lock.
- `domain/wildcard.py` and `domain/wildcard_points.py` (above).
- `services/wildcard.py`: `draw_due_weeks` (job), `reroll` (CLI), `score_due_weeks` (job), `rescore_all` (called by `recompute_all`, like the Wheel's).
- `services/prices.py: price_needs` and `services/live.py`: the running Wildcard stocks, after the players' and the Wheel's.
- `jobs/worker.py`: `draw_wildcard` (hourly at :05 and on start), `score_wildcard` (hourly at :15 and on start). `cli.py`: `run draw_wildcard`, `run score_wildcard`, `wildcard reroll WEEK_ID`.
- `startup_check.py`: no change to what blocks start; the existing warning for a missing `FINNHUB_API_KEY` adds "the Wildcard draws ticker rules only".
- Record Finnhub profiles for at least one stock per sector group plus one with an unmapped industry (`scripts/record_finnhub_fixtures.py`).
- Tests (fake provider and recorded Finnhub fixtures only): the draw never repeats last week's kind, respects the 150-stock floor and draws only ticker kinds without Finnhub; `fits` for each kind, including BRK-B and an unmapped industry; points for every place, ties, 1 and 2 entrants, a 0 wager, missed picks and void weeks; a Wildcard pick whose player's regular pick counts as missed isn't entered; `score_wildcard` waits for prices and retries; recompute rebuilds it; rerunning every job changes nothing.

**Done when** a frozen-time fake week runs lock → draw → picks → finalize → score_wildcard, Wildcard returns are stored, points match hand-checked numbers, and:

- the regular `week_results` are byte-for-byte what they'd be without the Wildcard;
- with a Wildcard price missing, the game's week still goes final on time;
- with no Finnhub key, lock, finalize and the Wheel run unchanged and the draw picks a ticker rule.

**As built** (2026-12-18):

- `domain/wildcard.py` (catalog, `draw`, `fits`, `SECTOR_GROUPS`) and `domain/wildcard_points.py` (`places`, `wildcard_points`, `regular_points`, `wildcard_season`, `regular_season`); pure, with unit tests.
- **Sector groups** (one constant, `SECTOR_GROUPS`): Technology = Technology, Semiconductors, Communications, Telecommunication. Health care = Health Care, Biotechnology, Pharmaceuticals, Life Sciences Tools & Services. Financials = Banking, Financial Services, Insurance. Energy & utilities = Energy, Utilities. Consumer = retail, food and drink, autos, apparel, leisure, Media. Industrials = machinery, aerospace, transport, building, plus Chemicals, Metals & Mining, Packaging, Paper & Forest. **Real Estate fits no group.** Cole kept these groups as built (2026-12-18). Checked against 21 recorded profiles (AAPL, MSFT, NVDA, T, JNJ, AMGN, JPM, BRK.B, XOM, NEE, KO, AMZN, TSLA, NFLX, CAT, BA, UPS, DOW, FCX, PLD, unknown).
- **The draw** picks a kind first (each kind equally likely, never last week's unless nothing else is left), then a rule of that kind. "Last week" is the week just before by date; if it had no rule, any kind may come up.
- **Entered** = a Wildcard pick whose player's regular pick isn't missed in `week_results` and whose stock didn't stop before the week (`services/wildcard.py: entries`). Only entered picks are fetched and scored; `rescore_all` clears a pick that is no longer entered.
- `week_points` gives each pick's place and points (status `waiting` / `scoring` / `scored`), computed on request for WC2.
- Wildcard picks reference `wildcard_rules.week_id`, so the database refuses a Wildcard pick for a week with no rule.

## Phase WC2 — API

**Build**

All Wildcard routes live in a new router, `api/wildcard.py`. Existing endpoints only gain a `wildcard` block; no existing field changes.

- `PUT /api/v1/weeks/{id}/wildcard/{participant_id}` with `{ticker, wager}`: own pick only; same window as regular picks; must fit the rule (422 `wildcard_rule_not_met`, with what was seen); 409 `ticker_taken`; 422 `invalid_wager`; 409 `wildcard_not_drawn`; 409 `regular_pick_required` (WC-D17); 503 `wildcard_check_unavailable`.
- `GET /api/v1/wildcard/check?ticker=`: does a stock fit this week's rule (for the picker).
- `GET /api/v1/wildcard/season/{yyyy}`: the Wildcard table (points, entries, wins, net wagered, shared ranks), the Regular points table, and a per-week breakdown. Two tables, no combined total (WC-D16).
- Week views (`/weeks/current`, `/weeks/{id}`, `/weeks/running`): a `wildcard` block with the rule, picks, wagers, returns (so far or final) and points, or `status: not_drawn`.
- `/standings/*`: unchanged.

**Done when** a seeded 5-week history with Wildcards returns the expected season tables and every existing endpoint's tests pass unchanged.

**As built** (2026-12-18):

- Router `api/wildcard.py`: `PUT /weeks/{id}/wildcard/{participant_id}` (`{ticker, wager}`), `GET /wildcard/check?ticker=` (fits, why not with what was seen, Finnhub's facts, `taken_by`), `GET /wildcard/season/{year}` (`wildcard` and `regular` tables, `weeks` breakdown, `pending` weeks still scoring, `seasons` for a switcher; 422 `invalid_season`).
- Services: `services/wildcard_picks.py` (submit, check; errors in the order: own pick, lock, rule drawn, regular pick, wager, ticker allowed, taken, fits) and `services/wildcard_board.py` (week block, season). `Research.company` reads industry and market cap from the cached profile (same cache as the stock page). The saved check keeps the market cap in whole dollars and when Finnhub was asked.
- Week views: a `wildcard` block with `status` (`not_drawn`, `open`, `running`, `scoring`, `scored`), the rule, and each pick (wager, what was seen, entered / why not once final, official prices and return, place, points). `/weeks/running` adds each pick's return so far, like the picks'. Standings and every existing field unchanged.
- Changing only the wager keeps the saved check (no Finnhub call); a new stock is checked again.

## Phase WC3 — Frontend

**Build**

- **This week:** a Wildcard card under the picks (after the Wheel's): the rule, your pick with a 0–5 wager control and a live "fits?" check, the others' picks and wagers, and places so far. The regular pick stays first and unchanged.
- **Wildcard page `/wildcard`** (in the desktop and tablet nav; a top-bar link on phones, like the Wheel): the Wildcard season table first, the Regular points table below it, a season switcher, past rules and results.
- **Standings:** unchanged, plus at most a small link to the Wildcard page.
- **Week detail / History:** a Wildcard section under the regular results: the rule, picks, wagers, places and points. Regular results stay as they are.
- **Rules:** a new "The Wildcard" section (points, wagers, ties, the saved market-cap check).

**Done when** `npm run build` and `npm test` pass and the screens work on the local stack in light and dark, at phone and desktop widths, and This week, Standings and History look and behave as before with no Wildcard drawn.

**As built** (2026-12-18):

- No backend changes. Types in `api/types.ts` (`WildcardWeek`, `WildcardPick`, `WildcardCheck`, `WildcardSeason`, …), `useWildcardSeason` in `api/hooks.ts`, display helpers in `lib/wildcard.ts` (name, wager words, places so far, error words), pieces in `components/WildcardParts.tsx`, page `screens/Wildcard.tsx`.
- **This week:** the Wildcard card shows only once a rule is drawn for the open or the running week, so with none drawn the page is as before. Open week: the rule, your Wildcard (ticker box with a live check against `/wildcard/check`, a 0–5 segmented wager, default 1; an empty box keeps your stock so only the wager changes), everyone's picks and wagers. Without a regular pick it says to make that first. Running week: places so far by return (provisional, ties share the higher place, worked out in the browser like the Wheel's Ahead / Behind), a pick whose player's regular pick is missing tagged "Not entered"; once scored, the API's places and points.
- **Week detail** (History → a week): a Wildcard card under the Wheel's, only when a rule was drawn: picks and wagers while open, then places, returns and points. The History list itself is unchanged.
- **Standings:** one muted line at the bottom linking to `/wildcard`.
- **Nav:** "Wildcard" (new `Icons.wildcard`, a card with a star) after "The Wheel" in the Game group and the tablet bar; on phones a top-bar link beside The Wheel and Rules.

## Recorded (2026-12-18)

- `context/PLAN.md`: a row in "Decisions made during the build" and the handoff line. Game rules are unchanged.
- `context/README.md`: in the reading list. `context/CHANGELOG.md`: "Plan: the Wildcard — plan approved; nothing built."
- Branch `wildcard-plan`, merged in PR #32. WC1–WC3 built on `wildcard-wc1`, `wildcard-wc2`, `wildcard-wc3`. During the build, update `context/ARCHITECTURE.md` (tables, jobs) and `context/DESIGN.md` (WC3).

## Verification

- Backend: from `backend/`, `uv run pytest` (with `TEST_DATABASE_URL` for integration), `uv run ruff check .` and `uv run ruff format --check .`.
- Manual: `docker compose up -d --build`, dev seed, `python -m app.cli run draw_wildcard`, submit Wildcards as two players in `/docs` (dev header), finalize a frozen fake week, `python -m app.cli run score_wildcard`, read `/api/v1/wildcard/season/2026`. Then unset `FINNHUB_API_KEY`, restart, and check the site starts, the game works, and a re-roll draws a ticker rule.
- Frontend: `npm run build`, `npm test`, screens at phone/desktop width, light and dark.
