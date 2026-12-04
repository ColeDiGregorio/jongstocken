# Research section — Build Plan v1

Dec 4, 2026 · @Cole · Status: **R1–R7 done and live** (approved by Cole 2026-12-04: D1–D8, allowed-only earnings, shared recently viewed). Market strip done and live (PR #25, D12). No Research work in progress.

A separate part of the site for looking up stocks before you pick: company facts, news, analyst views, earnings dates. It sits beside the game and doesn't change it. Data comes from Finnhub's free API.

## Phase status

| # | Phase | Status |
| --- | --- | --- |
| R1 | Finnhub client + research API (backend only) | Done (confirmed by Cole 2026-12-04; PR #15) |
| R2 | Stock page (frontend) | Done (confirmed by Cole 2026-12-04; PR #16; FINNHUB_API_KEY added to the server `.env`) |
| R3 | Market and Calendar tabs | Done (confirmed by Cole 2026-12-04; PR #17; deployed) |
| R4 | Links from the game into Research | Done (confirmed by Cole 2026-12-04; PR #18) |
| R5 | Watchlist per player | Done (PR #19; deployed 2026-12-04, migration 0006 ran) |
| R6 | Pick from your watchlist | Done (PR #20, merged 2026-12-04) |
| R7 | Financials, insider sentiment, live prices, links from Portfolios and Standings | Done (PR #21; merged and deployed by Cole 2026-12-04) |
| — | Market strip (S&P 500, Dow, Nasdaq, crude oil) at the top of every page | Done (PR #25; merged and deployed by Cole 2026-12-04) |

Same workflow as the game: one phase at a time, each on its own branch, with a CHANGELOG entry and manual test steps, then stop for Cole's confirmation.

## Decisions (confirmed by Cole 2026-12-04)

| # | Decision | Why |
| --- | --- | --- |
| D1 | Finnhub is added as a **second data source for Research only**. Tiingo stays the only price source for the game; scoring, portfolios and jobs never read Finnhub. | Keeps game results reproducible from stored Tiingo facts. Finnhub's daily price history (candles) is paid-only anyway. |
| D2 | **Finnhub answers aren't stored.** They're cached in memory in the api process (one uvicorn process today), with a time-to-live per endpoint; a restart just empties the cache. The one table is `research_views` (D9). | Research is a live view of outside data, not a game fact. |
| D3 | **On demand only.** No worker jobs. The api calls Finnhub when a page asks and the cache is empty or expired. | Three players and 60 calls a minute: on-demand is enough and keeps the worker game-only. |
| D4 | The browser never talks to Finnhub. The api proxies every call, so the key stays on the server and Access still covers everything. The key goes in a header (`X-Finnhub-Token`), never in a URL, so it can't end up in logs. | Same as Tiingo. |
| D5 | Research reads exactly one game table, `securities`, read-only: for ticker search and an "Allowed in the game" badge. It never writes game tables, and game screens are unchanged. | "Totally separate", but useful for the game. |
| D6 | Numbers go string → Decimal (`parse_float=Decimal`) and are returned as strings, like the rest of the API. | RULES.md "Money is Decimal", applied the same way everywhere. |
| D7 | A missing `FINNHUB_API_KEY` doesn't stop the site. Research answers 503 `research_not_configured` and the tab says so; `startup_check` only warns in prod. | Research is optional; the game must never go down because of it. |
| D8 | New nav group **Research** with three tabs: **Stocks**, **Market**, **Calendar**. | What Cole asked for: more tabs, separate from Game. |
| D9 | **Recently viewed is shared** by the three players: table `research_views` (one row per ticker: name, last viewer, time; migration 0005). A display table like `live_quotes`; the game never reads it. Saving a view never calls Finnhub. | Cole's answer to open question 3. |
| D10 | The **earnings calendar shows allowed stocks only.** | Cole's answer to open question 2. |
| D11 | **Live prices (R7) use Finnhub's websocket, whose key goes in its URL**: Finnhub refuses the `X-Finnhub-Token` header there (401, checked 2026-12-04). An exception to D4, for this one outbound connection: the URL is never logged (the websockets library's logger stays at WARNING; errors are logged by class name). The browser still never talks to Finnhub. Shipped with R7 (PR #21, merged and deployed by Cole 2026-12-04). | It's the only way Finnhub serves live trades. |

| D12 | **The market strip shows ETFs for the indices and crude oil**: S&P 500 = SPY, Dow = DIA, Nasdaq = QQQ, Crude oil = USO. The free key refuses the indices (`^GSPC`, `^DJI`, `^IXIC`: "Market data subscription required for CFD indices") and has no oil futures (`CL=F` answers zeros; OANDA oil is refused), checked 2026-12-04. The % change leads, since it follows the index closely; the price shown is the ETF's, labeled with its ticker, not the index level. Live trades with a 1-minute quote behind them. Shipped in PR #25 (merged and deployed by Cole 2026-12-04). | Cole's choice 2026-12-04 (over ETF-only labels or a paid/third data source). |

Touches core in `backend/app/config.py` (one new setting: `finnhub_api_key: SecretStr`), `backend/app/db/models.py` (`ResearchView`) and `backend/migrations/` (0005). Cole reviews those.

## What the free key can do (checked 2026-12-04 with Cole's key)

| Works (200) | Paid only (403) |
| --- | --- |
| `/quote`, `/stock/profile2`, `/company-news`, `/news` (market), `/stock/metric` (133 fields + quarterly/annual series), `/stock/recommendation`, `/stock/earnings` (surprises), `/calendar/earnings`, `/calendar/ipo`, `/stock/peers`, `/stock/insider-transactions`, `/stock/insider-sentiment`, `/stock/market-status`, `/stock/filings`, `/search`, `/stock/financials-reported` | `/stock/candle` (price history), `/stock/price-target`, `/stock/upgrade-downgrade`, `/news-sentiment`, `/stock/dividend` |

Limits: about 60 calls a minute (plus a per-second cap). The free plan is for personal, non-commercial use. A private three-player site fits that. Research pages show "Data from Finnhub" in the footer.

**No price chart in v1.** Candles are paid, and pulling history from Tiingo would use the 50-an-hour budget the game needs. Price moves are shown as numbers instead: 5-day, 13-week, 26-week and 52-week returns plus the 52-week high and low, all from `/stock/metric`.

## Phase R1 — Finnhub client + research API (backend)

**Build**

- `providers/finnhub.py`: a small `FinnhubClient` (httpx, header auth, Decimal parsing). It doesn't implement `PriceProvider` because it isn't a price source for the game. Errors: 403 → `ResearchUnavailableError`, 429 → `RateLimitedError`, other failures → `ProviderError`.
- A rate limiter of its own: 50 calls in any rolling minute and 20 in any second, in memory. It is separate from Tiingo's.
- `services/research.py`: one function per section; picks out the fields we show; TTL cache keyed by (endpoint, params). **Stale on error:** if Finnhub fails or the limiter refuses, return the last cached answer with `stale: true` rather than an error.
- `api/research.py`: router under `/api/v1/research`, needs a known player like every other route.
- Tests: recorded responses in `tests/fixtures/finnhub/` (re-record with `scripts/record_finnhub_fixtures.py`, about 12 calls, responses carry no key), served through respx. They cover: field picking, Decimal strings, cache hit/expiry, stale on error, limiter refusal, 403 → unavailable, no key → not configured, unknown ticker.
- `.env.example` already has `FINNHUB_API_KEY=` (empty).

**Endpoints**

| Endpoint | Finnhub calls | Cache | Returns |
| --- | --- | --- | --- |
| `GET /research/search?q=` | local `securities`; `/search` when fewer than 5 hits | 24 h | Up to 10 allowed stocks: ticker prefix first, then Finnhub name matches (allowed only) |
| `GET /research/stocks/{ticker}` | profile2 + quote | 24 h / 60 s | Name, logo, industry, exchange, market cap, IPO date, website; price, day change, day high/low, previous close; `allowed` badge |
| `GET /research/stocks/{ticker}/stats` | metric | 6 h | 52-week high/low (+ dates), 5D/13W/26W/52W return, beta, P/E, forward P/E, EPS TTM, dividend yield, profit margin, revenue growth; quarterly EPS series for a small chart |
| `GET /research/stocks/{ticker}/analysts` | recommendation + earnings | 24 h | Buy/hold/sell counts for the last 4 months; last 4 quarters EPS estimate vs actual and surprise %; next earnings date (from the earnings calendar cache) |
| `GET /research/stocks/{ticker}/news?days=7` | company-news | 15 min | Up to 20 headlines: source, time (ET), summary, link, image |
| `GET /research/stocks/{ticker}/peers` | peers | 24 h | Peer tickers with name, marked allowed or not (local lookup) |
| `GET /research/stocks/{ticker}/insiders` | insider-transactions | 6 h | Last 20 trades: who, buy/sell, shares, price, date |
| `GET /research/stocks/{ticker}/filings` | filings | 6 h | Last 10 SEC filings: form, date, link |
| `GET /research/market` | market-status + news | 1 min / 10 min | Open, closed or holiday; session; 20 top headlines |
| `GET /research/calendar/earnings?from=&to=` | calendar/earnings | 6 h | Reports in range (max 3 weeks), **only allowed stocks**, with before/after market and EPS estimate |
| `GET /research/calendar/ipo?from=&to=` | calendar/ipo | 6 h | IPOs in range: name, ticker, exchange, price range, status |

Sections are separate endpoints, so a page fills in piece by piece and one failure only blanks its own card. A cold stock page costs about 9 Finnhub calls; within the TTLs a repeat visit costs about 1 (the quote).

Shared recently viewed (D9): `GET /research/recent` (newest 12) and `POST /research/recent {"ticker"}` (the page calls it when it opens; never calls Finnhub).

Errors use the usual `{code, message}`: 503 `research_not_configured`, `research_busy` (limiter, nothing cached) and `research_unavailable` (Finnhub refused, failed or timed out, nothing cached); 404 `unknown_ticker`; 422 `invalid_ticker`, `invalid_range`. Finnhub can take 10+ seconds on some endpoints (filings), so the client waits up to 30 s.

**Done when:** `uv run pytest` passes with no network; with the real key locally, `curl /api/v1/research/stocks/AAPL` and `/research/market` return data; a second call within the TTL makes no Finnhub request (shown in the debug log).

## Phase R2 — Stock page (frontend)

**Build**

- Recently viewed (shared, D9) comes from `GET /research/recent`; the stock page posts to it when it opens.
- Nav: a new **Research** group under Game, with Stocks, Market and Calendar. On the phone tab bar there's room for one more icon, so "Research" opens Stocks and the other two are pill tabs at the top of the page.
- `/research` is a search box (local tickers, so it's instant) plus the shared recently viewed list, showing who looked last.
- `/research/:ticker` shows these cards, each loading on its own:
  1. **Header:** logo, name, ticker, industry, price and today's change, an "Allowed in the game" or "Not allowed" badge, website link.
  2. **Stats:** a grid of 52-week range (bar with today's price), period returns, beta, P/E, EPS, dividend yield, market cap.
  3. **Analysts:** a stacked bar of buy/hold/sell over 4 months.
  4. **Earnings:** the next report date (with a "reports this game week" flag), and a dot chart of the last 4 quarters, estimate vs actual.
  5. **News:** this week's headlines, opening in a new tab.
  6. **Peers:** chips that link to each peer's page.
  7. **Insiders** and **Filings:** compact lists, collapsed by default.
- Each card has loading, error, empty and data states, as in HOW_IT_WORKS. A `stale` answer shows a small "as of {time}" note.
- Built from `components/ui` and DESIGN.md tokens. The two new charts go in `components/charts/`.

**Done when:** at 375 px and 1280 px, searching "apple" and opening AAPL shows every card; a ticker that isn't allowed shows the badge; with the key removed the page says Research isn't set up; `npm run build` and `npm test` pass.

## Phase R3 — Market and Calendar tabs

**Build**

- `/research/market`: market status pill (open, pre-market, closed, holiday), top headlines.
- `/research/calendar`: a segmented control for Earnings and IPOs; This week / Next week / Week after. Earnings are grouped by day, then before open / after close, each row linking to its stock page. The week boundaries are the game's (Tuesday to Monday, from `domain/calendar`), so "this game week" means the same thing everywhere.
- DEPLOY.md: add `FINNHUB_API_KEY` to the server `.env`, then `docker compose up -d --build`.

**Done when:** at both widths the Market tab shows status and news, and the Calendar shows this game week's earnings for allowed stocks only, with links that open the stock page.

## Phase R4 — Links from the game into Research (approved by Cole 2026-12-04)

The first change to game screens. Display only: no game rule, endpoint or table changes.

**Build**

- Picked tickers open their stock page: This week (your pick, the picks list, Running now) and a week's page under History. Portfolios is left alone (its rows hold a Roll over button, and a link can't contain a button).
- An **earnings badge** ("Earnings Thu") on a pick whose company reports during that week, on This week only. One call to `/research/calendar/earnings` per week shown (cached 6 h on the server). A report counts only if it can move the week's return: not before the open on the first day (that's already in the start price, the open) and not after the close on the last day (after the end price). The pick form's hint also says when a checked ticker reports that week.
- If Research is off or Finnhub fails, the badges just don't show; game screens never show a Research error.

**Done when:** at both widths, tickers on This week and a History week open the stock page, and a pick that reports during its week shows the badge.

## Phase R5 — Watchlist per player (approved by Cole 2026-12-04)

**Build**

- Table `watchlist_items` (migration 0006, core): `participant_id` FK, `ticker` (uppercase), `added_at`; primary key (participant, ticker). Your own list only; at most 25 stocks. Not a game fact; the game never reads it.
- `GET /research/watchlist` (yours, newest first), `PUT /research/watchlist/{ticker}` (add; adding twice is fine), `DELETE /research/watchlist/{ticker}`. None of them calls Finnhub, so the watchlist works without a key. 409 `watchlist_full` past 25 (409 rather than 422: the ticker is fine, the list is full).
- Stock page header: a Watch / Watching toggle. `/research`: a "Your watchlist" card above Recently viewed, each row with price and today's change (the stock's cached overview) and the earnings badge for this game week.

**Done when:** at both widths you can add and remove a stock from its page, the list shows on /research with prices, and another player doesn't see your list.

## Phase R6 — Pick from your watchlist (chosen by Cole 2026-12-04)

Frontend only; no game rule changes.

- In This week's pick form, "From your watchlist" lists your watched stocks as small buttons, each with "Earnings Thu" when it reports during the week being picked for. A tap fills the ticker box; the usual allowed check, hint and Submit still apply, so nothing is saved by the tap itself.
- A stock another player already picked is greyed out (its tooltip says who); so is your current pick.
- With an empty watchlist, a line points to Research. If the watchlist can't load, the form works as before.

**Done when:** at both widths, tapping a watched stock fills the box and shows the check, and taken stocks can't be tapped.

## Phase R7 — More stock data, live prices, links from Portfolios and Standings (asked for by Cole 2026-12-04, in one merge)

**Build**

- **Financials:** `GET /research/stocks/{ticker}/financials`, the last 4 annual reports as filed (Finnhub `/stock/financials-reported`, `freq=annual`, cached 24 h): revenue, gross profit, operating income, net income, diluted EPS, operating cash flow, capital spending, free cash flow. Only the picked-out numbers are cached, not the reports' hundreds of lines. US-dollar reports only (10-K, 20-F, 40-F; amendments skipped). Quarterly reports aren't used: a 10-Q's figures are year to date. Per-share numbers are as filed, so EPS isn't adjusted for later splits (NVDA's 2024 split shows as a drop): the card shows net income growth, not EPS growth, and says so.
- **Insider sentiment:** `GET /research/stocks/{ticker}/insider-sentiment`, Finnhub's monthly share purchase ratio (MSPR, −100 only selling to 100 only buying) and net shares for the last 12 months (cached 24 h). Shown at the top of the Insiders card.
- **Finnhub symbols:** the SEC-based endpoints (filings, insider trades, insider sentiment, reported financials) want `BRK-B`; with `BRK.B` they answer empty. They now get the dash form; the rest keep `BRK.B`. This fixes empty Insiders and Filings cards for class shares.
- **Live prices (D11):** one websocket to Finnhub per api process, opened when the first page asks and closed a minute after the last one leaves, subscribed to the tickers pages are showing (at most 50, the free tier's cap). `GET /research/live?tickers=AAPL,MSFT` (at most 30) streams the newest trade per ticker as Server-Sent Events, at most once a second, with a heartbeat every 15 s; it ends after 10 minutes and the browser reconnects. The stream releases its database connection once the player is checked. Stock page header and watchlist rows move with it ("Live" badge, "Last trade 11:15 AM ET"); the change is against the previous close. Without a key, or if the stream fails, the page keeps the quote. Display only: the game never reads it. One connection per key, so running the local stack with the same key while the server streams can cut one of them off.
- **Links:** Portfolios holdings (held, rolling, awaiting prices) and Standings' weekly results open the stock page. Frozen holdings (stopped trading, the row with Roll over) and missed picks don't link.

**Done when:** at both widths, AAPL shows Financials and the insider chart, its price moves with a "Live" badge during market hours, the watchlist moves too, and Portfolios and Standings rows open the stock page.

## Market strip (asked for by Cole 2026-12-04)

A thin markets bar at the top of every page, like a newspaper's: S&P 500, Dow, Nasdaq and crude oil with today's change (D12).

- `GET /research/indexes`: one quote per ETF (SPY, DIA, QQQ, USO) from the same 1-minute `quote` cache stock pages use. However many people have the site open, that's at most 4 Finnhub calls a minute out of the 50 our limiter allows, and opening SPY's page right after reuses the strip's quote. One ETF failing shows as "—"; all failing is the usual 503.
- The page asks once a minute, only while the tab is visible, with no retries. Live trades come over the existing websocket (`/research/live`, 4 of its 50 symbols, no REST calls); the change is against the previous close, as on the stock page.
- Each item opens the ETF's stock page. With Research off or Finnhub down, the strip just isn't there (game screens never show a Research error).

**Done when:** at 375 px and 1280 px the strip shows all four with their change, moves with a "Live" dot during market hours, opens the ETF's page on a tap, and disappears without a key.

## Not in v1 (ideas for later, each needs Cole's OK)

- **Price chart:** needs paid Finnhub candles, or a second Tiingo budget. Cole: not now (2026-12-04).

## Open questions for Cole

None open. Answered: company names (found in R1: `securities.name` is empty, since Tiingo's ticker list has no names). Cole chose **A** (2026-12-04): when the local search has fewer than 5 hits, Finnhub's `/search` (cached 24 h) adds name matches, kept only for allowed stocks; it also fills in names for local hits. If Finnhub can't answer, search returns the local hits. Peers and earnings rows stay ticker-only when we have no name.
