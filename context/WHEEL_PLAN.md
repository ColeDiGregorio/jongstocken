# The Wheel — Build Plan v1

Dec 4, 2026 · @Cole · Status: **Plan approved by Cole 2026-12-04 (W-D1–W-D11).** W1–W3 merged (PRs #26–#28). W4 (the Wheel page and its slot machine) built on branch `wheel-w4`, waiting for Cole.

A benchmark that doesn't think: every week the Wheel "picks" one stock at random. It never wins a week and never takes a rank, but every week each player either **beat the Wheel** or **lost to it**, and that record is tracked. The question it answers: **are we better than random?**

The game itself doesn't change: winners, standings, the missed-pick penalty and both portfolios work exactly as today.

## Phase status

| # | Phase | Status |
| --- | --- | --- |
| W1 | The spin, the Wheel's results and prices (backend) | Done (PR #26, merged by Cole 2026-12-04) |
| W2 | API: the Wheel in week views, "vs the Wheel" scoreboard, its portfolio (backend) | Done (PR #27, merged by Cole 2026-12-04) |
| W3 | Frontend basics | Done (PR #28, merged by Cole 2026-12-04) |
| W4 | The Wheel page: a slot machine that replays the week's spin and pulls random stocks for fun | Built (branch `wheel-w4`), waiting for Cole |

Same workflow as the game: one phase at a time, each on its own branch, with a CHANGELOG entry and manual test steps, then stop for Cole's confirmation.

## Decisions (confirmed by Cole 2026-12-04)

| # | Decision | Why |
| --- | --- | --- |
| W-D1 | **A benchmark, not a competitor.** The Wheel never wins or shares a week and has no rank in standings. Each week every player gets a result **vs the Wheel**: beat, lost or tied (by effective return, rounded to 8 places like every result). Those records are tracked weekly, monthly and overall. | Cole: "more like a benchmark, but we want to track if we lost to it." |
| W-D2 | **It spins right after the week locks** (normally Monday 4:00 PM ET), from stocks nobody picked that week, and buys at the same first open as everyone. | Picks are final by then: the Wheel can't take a stock someone wanted, and nobody can react to it. |
| W-D3 | **It can land on any stock the players can pick** (an active allowed security), minus that week's picks. To keep a stock with no trades from blocking the Wheel's result, a drawn stock must have traded (a Tiingo bar with volume) on each of the 5 trading days before the lock day; if not, it spins again (at most 5 tries). No price floor and no index list. | Same menu as the players. The 5-day check is a data-safety check, not a choice of stocks. |
| W-D4 | **A missed pick is unchanged:** the worst *player's* return; the Wheel's return never counts, and nobody is credited $1 in a Wheel stock. A missed player still gets a result vs the Wheel, from that effective return. | Cole: yes. Follows from W-D1 too: the Wheel isn't in the game's scoring. |
| W-D5 | **A void week stays void** (all three players missed). The Wheel's return is still recorded, but nobody has a result vs it that week. | Cole: yes. |
| W-D6 | **Its stock stops trading → it stays cash** at its last close (no rollover). | Cole: yes. Nobody decides for the Wheel. |
| W-D7 | **No spin that week** (Tiingo down all evening, worker down) → **the Wheel sits the week out**, shown as "no spin". Nobody has a result vs it that week. The game's finalize never waits for the Wheel. | Cole: yes. |
| W-D8 | **It starts with the first week** (week 1, Dec 8–14, locks Mon Dec 7, 4:00 PM ET). If W1 is deployed after that lock but before week 1 goes final (Mon Dec 14, 7:00 PM ET), the hourly job spins it on its own; after that, Cole spins it once with `cli.py spin 1`. Either way: the same pool and 5-day check as of that week's lock, bought at that week's first open. | Cole: "first week starts with us." The draw uses only randomness, never prices after the lock, so a late spin is just as fair. |
| W-D9 | **Its own tables, not a participant.** One new fact table `wheel_picks` (week_id PK → weeks, security_id → securities, pool_size, tries, spun_at) plus a derived column `return_pct` (NULL until scored; rebuilt by `recompute`, like week_results). Migration 0007. | Players, standings and the game's scoring can't pick it up by accident. A participant row would mean skipping it everywhere players are listed, ranked or scored. |
| W-D10 | **The Wheel has its own portfolio:** $1 in every stock it lands on, held forever, cash when a stock stops. Never part of Shared. | The long-run answer to "are we better than random". Nobody puts real money in it. |
| W-D12 | **The Wheel gets its own page, `/wheel`,** with a **slot machine** (not a roulette wheel): opening it spins the reels onto this week's Wheel stock. (Added by Cole 2026-12-04.) | Cole: "a casino-like slot machine will spin landing on the stock it picked." Tickers stay readable on reels at phone width; a roulette wheel with 6,000+ stocks can show only a few slices. |
| W-D16 | **A Slots / Roulette switch.** The roulette wheel has 37 pockets with no stock names: the wheel turns, the ball runs the other way, drops into a pocket, then the stock shows in the hub. The choice is remembered on the device. | Cole: "I also want to be able to switch to a roulette wheel … it will land then show you the stock." |
| W-D13 | **Pull the lever for a random stock, just for fun:** from the same pool as the Wheel (every stock the players can pick, equally likely); a stock already picked for the week taking picks is tagged. A pull is never stored and never counts for anything. | Cole: "allow us to use the slot machine to pull a random stock." |
| W-D14 | **A pulled stock shows its details** (name, price, today's change, market cap, industry, from Research) and a link to its Research page. No "use as my pick" button. | Cole chose details + Research link. |
| W-D15 | **The Wheel's portfolio moves to the Wheel page;** Portfolios loses its "The Wheel" tab and links there. | Cole chose a new nav page for the Wheel. |
| W-D11 | **Name: "The Wheel"** in code and API (`wheel`). The name shown on the site is one frontend constant, so a nickname later is a one-line change. | Cole: the frontend name may get a nickname later. |

## How it works

**The spin** (W1). A new job `spin_wheel` runs every hour at :05, so just after each lock (lock_week runs at 1:00 and 4:00 PM), and once when the worker starts. For every **locked** week without a `wheel_picks` row (even mid-week: a late spin is just as fair, W-D8):

1. Pool = active allowed securities, minus that week's picks, minus stocks with `last_trade_date` set.
2. Draw one with `secrets.SystemRandom` (the OS's randomness, unseeded, so nobody can predict it).
3. Check it: one Tiingo request for the 5 trading days before the lock day (the lock day's own bar isn't published yet at 4:05 PM); every day needs a bar with volume. Nothing is stored. If it fails, or Tiingo doesn't know the ticker, draw again; after 5 tries, retry next run. A rate limit or Tiingo error stops the run and saves nothing.
4. Save the `wheel_picks` row.

Idempotent: a week that already has a row is skipped. A week that is already final is never spun by the job, only by `cli.py spin WEEK_ID` (W-D7, W-D8). The draw (`spin(pool, rng)`) is pure, in `domain/wheel.py`; tests pass a seeded `random.Random`.

**The Wheel's result** (W1). Its return uses the same formula as a pick (`domain.scoring.pick_return`: first open to last close, splits applied, a stopped stock ends at its last close). It's scored by its own job `score_wheel` (every hour at :10, after finalize_week at :00), only once the game's week is final or void: the game's week goes final without waiting for the Wheel, and if the Wheel's price is missing it simply retries next hour. `recompute` rebuilds it too.

**Vs the Wheel** (W2). Pure `domain/wheel.py: versus(player_returns, wheel_return)` → beat / lost / tied per player for one week, from `week_results.effective_return_pct` and `wheel_picks.return_pct`. No result when the week is void, the Wheel didn't spin, or its return isn't scored yet. Records are computed on request, never stored.

**Prices.** `price_needs` adds the Wheel: its running pick (fetched with the players' running picks) and its held positions. `snapshot_live` adds the running Wheel stock for the This week view. Cost: one more ticker per week (held positions grow by 4 a week instead of 3) and at most 5 requests per spin. Well inside the 40-an-hour cap.

**What doesn't change:** picks, the lock, the game's finalize, winners, the missed-pick penalty, standings rankings, players' portfolios and the Shared portfolio.

## Phase W1 — The spin, the Wheel's results and prices (backend)

**Build**

- Migration `0007` + `models.py` (core, Cole reviews): table `wheel_picks` (W-D9).
- `domain/wheel.py`: `spin(pool, rng)`. Tests: seeded draws, empty pool.
- `services/wheel.py`: `spin_due_weeks` (job), `spin_by_hand` (CLI), `score_wheel` (job), `rescore_all` (recompute).
- `services/prices.py` / `services/fetching.py`: Wheel picks in `price_needs`. `services/live.py`: the running Wheel stock. `services/results.py`: `recompute_all` also rescores the Wheel.
- `jobs/`: jobs `spin_wheel` (hourly at :05) and `score_wheel` (hourly at :10), both also on worker start. `cli.py`: `run spin_wheel`, `run score_wheel`, `spin WEEK_ID`; `recompute` also rebuilds the Wheel.
- Tests (fake provider only, no Tiingo): pool excludes the week's picks and stopped stocks; 5-day check retries and gives up after 5; rerun spins nothing new; a final week isn't spun by the job but is by the CLI; the Wheel's return with a split and with a stock that stops mid-week; the game's finalize doesn't wait for it; the game's week results are identical with and without the Wheel.

**Done when** a frozen-time fake week runs end to end: lock → spin → prices → finalize → score_wheel; the Wheel has a return; the players' `week_results` are byte-for-byte what they'd be without it; rerunning every job changes nothing.

## Phase W2 — API (backend)

All read-only, computed on request (`services/wheel_board.py`, pure comparison in `domain/wheel.py`); nothing stored. Existing fields are unchanged; the Wheel is only added.

- Week views (`/weeks/current`, `/weeks/{id}`, `/standings/weekly/{week_id}`): a `wheel` block: `status` (`waiting` = not spun yet, spins at `spins_at`; `spun`; `sat_out` = its stock stopped before the week; `no_spin` = the week went final without one), `ticker`, `pool_size`, `spun_at`, and the official `start_price`, `end_price`, `return_pct` once scored.
- `/weeks/running`: the same block plus its return so far (`latest_price`, `return_so_far`, `as_of`, `source`), worked out like the players' (latest close, moved by a newer live quote).
- `/standings/weekly/{week_id}`: each result gets `vs_wheel` (`beat` / `lost` / `tied`; null in a void week or without a Wheel result). It compares the effective return, so a missed pick is compared with its penalty. Winners are unchanged: the Wheel never wins.
- New router `api/wheel.py`:
  - `GET /api/v1/wheel/scoreboard?scope=overall|YYYY-MM`: per player (biggest edge first), weeks compared, beat / lost / tied, their sum of weekly %, the Wheel's over the same weeks, and the edge (the difference); the Wheel's sum over all compared weeks; `weeks_any_beat` (at least one of us beat it) and `weeks_wheel_beat_all`. `not_compared` lists the finalized weeks left out, with why: `void`, `no_spin`, `sat_out` or `not_scored`. Bad scope: 422 `invalid_scope`.
  - `GET /api/v1/wheel/portfolio`: $1 in every stock it landed on (locked, final and void weeks), valued like the players' portfolios (`services/valuation.py` now values anything with a key and legs); status `held` or `cash`. Never in Shared.

**Done when** a seeded 5-week history with the Wheel returns the expected scoreboard and every existing endpoint's tests still pass unchanged.

## Phase W3 — Frontend basics

- **This week:** a Wheel card beside the picks. Before the lock: "Spins Mon 4:00 PM". After: its ticker, "1 of 6,231 stocks", and its return so far, with each player marked ahead of or behind it.
- **Week detail / History:** the Wheel's stock and return, and each player's beat / lost / tied (a small "Lost to the Wheel" tag is the point).
- **Standings:** a "vs the Wheel" card above the tables: each player's record (for example 7–3–0) and % edge, monthly and overall. The Wheel isn't in the ranked tables; a muted reference line under them shows its sum of %.
- **Portfolios:** the Wheel's portfolio as its own entry, apart from the players' and Shared.
- **Rules:** a short section on how the Wheel works.
- Its own muted color (`--wheel`), not a player color. Its display name is one constant (`WHEEL_NAME` in `src/lib/`), so it can be nicknamed later (W-D11).

**Done when** `npm run build` and `npm test` pass and the screens above show the Wheel on the local stack (dev seed with a spun, final week), in light and dark, at phone and desktop widths.

**As built** (details in context/DESIGN.md, "The Wheel"):

- **This week:** a Wheel card under the picks (left column on desktop): its stock, "1 of N stocks", start → latest price and return so far, then each player's Ahead / Behind / Level badge (provisional, from the two returns so far; the official beat / lost / tied is the API's once the week is final), and "Next spin …" for the open week. Before the first lock: "Spins Mon Dec 7, 4:00 PM ET". Locked but not spun yet: "Spinning…".
- **Standings:** "vs the Wheel" card above the Overall and Monthly tables: per player beat–lost–tied, weeks, edge (big number), their sum vs the Wheel's; a "Losing to the Wheel" tag when lost > beat; footer with the edge's meaning, weeks at least one of us beat it, weeks not compared and why. Under the Sum of % table, a dashed reference line with the Wheel's sum ("for reference, not ranked"). Weekly: "Lost to the Wheel" tag on a row, "Beat / Tied the Wheel" in its meta, and a reference line with the Wheel's stock and return.
- **History:** the Wheel's return as a dashed tick on each row of the dot plot (legend: The Wheel); each finished week's meta says who lost to it ("Jon lost to the Wheel", "Nobody lost to the Wheel", "The Wheel beat everyone").
- **Week detail:** the same tag and words on results, and a "The Wheel" card: its stock, prices, return, or why it has none (spins at …, no spin, sat out).
- **Portfolios:** a "The Wheel" tab after Shared (`/portfolios?show=wheel` opens it): value, gain, cash, holdings (Cash badge for a stopped stock), and a "How it works" card.
- **Rules:** a "The Wheel" section.
- **Name and color:** `WHEEL_NAME` / `WHEEL_REF` in `src/lib/wheel.ts` (a nickname is a two-line change there); `--wheel` (#64748b, both themes) in tokens.css; its avatar is a wheel icon on `--wheel`.

## Phase W4 — The Wheel page and its slot machine

**Built** (W-D12–W-D15):

- **Backend** (read-only, no new tables, no provider calls): `services/wheel_machine.py` and two routes in `api/wheel.py`. `GET /wheel/pull`: one random stock (the Wheel's pool and its pure `spin`), with name, exchange, pool size and `taken_by` (who picked it for the week taking picks). `GET /wheel/reel?n=40` (max 60): distinct random tickers to show on the reels. Both `Cache-Control: no-store`; 409 `empty_pool` with no stocks.
- **Page `/wheel`** ("The Wheel" in the desktop and tablet nav; a top-bar link on phones, since the bottom bar holds five): the slot machine (hero), the stock it landed on (details from Research's overview: 2 Finnhub calls, cached; plus this week's return so far), the "vs the Wheel" card (overall) and its portfolio (moved from Portfolios).
- **The machine** (`components/SlotMachine.tsx`, `lib/slot.ts`): three reels of tickers, blurred while fast, each stopping a beat after the one before with a small settle, onto the same ticker on the payline; a row of lights that chase while spinning and flash on the win; a lever on the side from tablet width (the "Pull the lever" button is the accessible control). Opening the page replays this week's spin; "Back to this week's" after a pull. Reduced motion: no spin, the result shows at once.
- **Roulette** (W-D16, `components/RouletteWheel.tsx`): a Slots / Roulette switch in the page head (saved in localStorage, `jongstocken-wheel-machine`). A static rim and ball track, a rotor of 37 red / black pockets (the zero pocket in --wheel) that turns 3+ turns, a ball that runs the other way 4–5 turns on the track, drops in, bounces twice and settles; the hub shows "?" while it spins and pops the ticker in when it stops. The pocket is decoration (`lib/slot.ts: landingPocket`, `rouletteTurn`); the stock is still the API's. Switching machines replays the current stock on the other one.
- Links: This week's Wheel card ("Spin it yourself"), Portfolios' Players compared card, Rules.

**Done when** backend tests and lint pass, `npm test` and `npm run build` pass, and the page shows the spin, a pull and the details at phone and desktop widths, light and dark.

## Later (not in this plan)

- A chart of each player's cumulative return vs the Wheel's.
- "How often would 1,000 random pickers have beaten you": needs prices for many more stocks, so it must be planned against the Tiingo budget first.
