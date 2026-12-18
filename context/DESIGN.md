# jongstocken — Frontend Design Spec v1 (Superseded by v2)

> **Superseded 2026-12-18:** The frontend was redesigned to **v2 ("Modern Financial Broadsheet")** in phases RD1–RD6. Read **[REDESIGN_PLAN.md](REDESIGN_PLAN.md)** as the active visual, token, navigation, and screen spec before touching UI code. The state contracts below (loading skeletons, error notes, stale freshness, empty states, Cloudflare Access reload banner) remain in effect.

Dec 3, 2026 · @Cole

The jongstocken frontend is a calm, light, phone-friendly web app on top of the /api/v1 backend, styled with the tokens and components below.

## How Claude Code uses this spec

This spec covers the frontend only. The backend plan (jongstocken — Build Plan v1, in context/PLAN.md) stays the source of truth for game rules, scoring and the API; this spec never changes them.

1. Copy this spec into context/DESIGN.md and add a pointer to it in context/README.md, so every session reads it before touching UI code.
2. Start only after backend phase 8 is done and the backend additions below are built.
3. Build the frontend phases in order, one at a time. A phase is done when its "Done when" check passes, CHANGELOG.md has an entry, and you have given step-by-step manual test instructions (desktop and phone width). Then stop and wait for Cole to confirm.
4. Use only the tokens and components defined here. No new colors, font sizes, shadows or one-off styles; if a screen needs one, propose it first.
5. The frontend talks only to /api/v1. No game logic in the browser: returns, winners and standings always come from the API, never recomputed in the UI.
6. If the spec is ambiguous, ask instead of guessing.

**When something unexpected comes up.** If you hit a problem this spec or the backend plan didn't foresee (an API gap, a layout that breaks on a phone, a chart that can't show the data honestly, a library limit), stop before working around it. Scan the whole project: both plans, context/, the frontend and backend code, and the tests. Weigh the options against the full scope (game rules, data model, API, deployment behind Cloudflare Access, and later features), not just the component in front of you. Then present the best solution to Cole, with the other options and their trade-offs, and wait for his go-ahead before building it. Once he decides, record it in context/DESIGN.md (or PLAN.md for backend changes) and CHANGELOG.md.

## Design principles

The look is calm and editorial: lots of white space, hairline borders, and almost no color outside the data.

- **Whitespace first.** Every card and section gets room to breathe; never cram a screen.
- **Flat, not shadowed.** Depth comes from 1px borders and the off-white canvas behind white cards. Shadows only on floating things (tooltips, popovers, menus).
- **Color means something.** The UI is about 90% neutral. Color is used only for data (charts, player colors), gains and losses, status, and the one active thing on screen.
- **One focus per card.** The headline number or list goes on top; details, filters and extra metrics sit behind tabs, pills and tooltips.
- **Phone first.** The three of you will mostly check it on phones, so every screen is designed at 375px wide first, then widened for desktop.
- **Numbers line up.** All figures use tabular numerals and right alignment in lists.

## Design tokens

Every color is a CSS variable with exactly one value; components use the variable, never a raw hex. Light mode only for v1.

| Token | Value | Used for |
| --- | --- | --- |
| --canvas | #F7F8F7 | Page background behind cards and the nav |
| --surface | #FFFFFF | Cards, inputs, modals, tooltips |
| --border | #EAEAEA | 1px card outlines, outlined pills |
| --divider | #F3F4F6 | Row dividers inside cards, progress-bar tracks |
| --pill-active | #ECEEEF | Active nav item, active tab or segment |
| --text | #111827 | Headings, hero numbers, row titles |
| --text-muted | #6B7280 | Micro-labels, timestamps, subtitles, chart axes |
| --ink | #111111 | Primary buttons (Submit pick, Roll over) |
| --accent | #3B82F6 | Single-series charts (one portfolio), focus rings, links |
| --accent-wash | rgba(59, 130, 246, 0.18) → 0 | Gradient under single-series line charts |
| --gain | #15803D | Positive returns and deltas |
| --loss | #DC2626 | Negative returns and deltas |
| --badge-info-bg / -fg | #E0F2FE / #0369A1 | Neutral info tags ("Running", "Open") |
| --badge-warn-bg / -fg | #FFEDD5 / #9A3412 | Attention tags ("Missing", "Frozen", "Awaiting prices") |
| --badge-good-bg / -fg | #DCFCE7 | Winner tag, background; text uses --gain |

**Player colors** are used only where players are compared (multi-line charts, avatars, legend dots). Each also has its name next to it, so color is never the only cue.

| Player | Token | Value |
| --- | --- | --- |
| Cole | --player-cole | #2563EB |
| Jon | --player-jon | #B45309 |
| Aditya | --player-aditya | #7C3AED |

The player-to-color mapping lives in one file keyed by participant id, not by name, so a renamed player keeps their color. All text colors above pass WCAG AA (4.5:1) on white; the design file's lighter green (#16A34A) was swapped for #15803D because it failed that check.

## Typography, layout and spacing

One font, Inter, self-hosted through @fontsource/inter (no calls to Google Fonts), with tabular numerals on every number.

| Style | Size / weight | Tracking | Color | Used for |
| --- | --- | --- | --- | --- |
| page-title | 22px / 500 | -0.02em | --text | Page headings |
| hero | 32px / 600 (28px under 768px) | -0.02em | --text | The one big number on a card |
| micro-label | 11px / 600, ALL CAPS | +0.07em | --text-muted | Card labels ("THIS WEEK", "STANDINGS") |
| body | 14px / 400 or 500 | 0 | --text | Row titles, body text |
| meta | 12px / 400 | 0 | --text-muted | Timestamps, subtitles, axis labels (11px on charts) |
| pill | 13px / 500 | 0 | --text | Buttons, tabs, segments |

Numbers use font-variant-numeric: tabular-nums everywhere. Returns always show a sign and two decimals (+3.42%, −1.07%, using a real minus sign); dollar values show two decimals ($1.24).

**App shell**

- **Desktop (1024px and up):** fixed 232px left nav on --canvas with a 1px right border; links grouped under micro-label headers; the active link sits on an --pill-active pill. Main content is centered, max-width 1280px, 32px outer padding.
- **Tablet (768–1023px):** the nav collapses to a top bar with the app name and pill tabs under the page title.
- **Phone (under 768px):** a sticky bottom tab bar (white, 1px top border, 4 tabs: This week, Standings, Portfolios, History) with the active tab on a pill; content is one column with 16px side padding.

**Grid.** Bento layout on a 12-column grid: a full-width hero card on top, then an 8/4 split (main content + side rail), or 6/6 for paired lists. Under 768px everything stacks into one column.

**Spacing and radius.** 4px spacing scale (4, 8, 12, 16, 20, 24, 32). Card padding 24px (20px on phones); grid gap 16px. Radius 14px for cards, 8px for inner blocks, 9999px for pills, badges and tabs. Cards have border: 1px solid var(--border) and no shadow; floating layers use 0 4px 12px rgba(0, 0, 0, 0.06).

**Motion.** 150–200ms ease-out for hovers, tab changes and tooltips; nothing bouncy. Respect prefers-reduced-motion by turning transitions off.

## Components

Build these once in components/ui/ and compose every screen from them.

| Component | Spec |
| --- | --- |
| Card | --surface, 1px --border, 14px radius, 24px padding. Header row: micro-label left, optional outlined pill or icon right. One primary focus per card |
| Button (primary) | Pill, 36px tall (44px on phones for touch), --ink fill, white text. Only one per screen |
| Button (outlined) | Pill, 36px, white fill, 1px --border, --text label |
| Tabs | Pill tabs under the page title; active = --pill-active, inactive = transparent |
| Segmented control | Compact pill switcher inside a card (e.g. Sum of % / Wins / Picks value); active segment on --pill-active with a 600-weight label |
| List row | 32px circle avatar (player initial on their player color, white letter) or ticker monogram; two-line stack (title + meta); right-aligned tabular value; --divider line between rows |
| Return value | Signed % in --gain or --loss, with an up or down arrow so the sign isn't color-only; 0.00% stays --text |
| Badge | Pill, 12px / 500 text, soft background from the badge tokens: Winner, Missing, Frozen, Open, Running, Void, Awaiting prices |
| Ticker input | 44px tall, uppercase as you type, checks the ticker with GET /tickers/{symbol} after 300ms of no typing; shows the company name or the error inline under the field |
| Countdown | "Locks in 2d 4h" in meta style, switching to minutes under an hour; reads the lock time from the API, never computes the market close itself |
| Progress bar | 6px tall, rounded, --divider track, single fill color, % right-aligned |
| Tooltip | White card, 1px --border, floating shadow, key-value rows in body/meta styles |
| Skeleton | --divider blocks the shape of the content, used while loading; no spinners on full screens |
| Toast | Small bottom card that confirms an action ("Pick saved: NVDA") and fades after 3s |

**Accessibility.** Every interactive element is reachable by keyboard, with a visible 2px --accent focus ring. Touch targets are at least 44px on phones. Charts get a text summary or table alternative for screen readers.

## Charts

Charts are quiet: thin lines, no heavy gridlines, small muted axes, and the data in color.

**Style rules**

- Lines 2px; single-series lines in --accent with the --accent-wash gradient underneath; multi-player charts use player colors with no wash.
- At most one faint horizontal gridline set (--divider); no chart borders, no 3D, no pie charts.
- Axis labels 11px --text-muted; y-axis on the right for money, with the fewest ticks that read clearly.
- On return charts the zero line is drawn darker (--border at full strength) because above/below zero is the point.
- Label lines directly at their right end (player name + latest value) instead of a separate legend when there are 3 lines or fewer.
- Reference lines (dollars put in, zero) are thin and dashed, with a small pill label.
- Hover (desktop) or tap (phone) shows a vertical crosshair and the Tooltip card.
- Empty or one-point data shows a short message, not an empty axis.

**The charts the app needs**

| Chart | Shows | Form |
| --- | --- | --- |
| This week, live | Each player's return so far this week | Horizontal bars around a zero line, one per player, sorted best first; marked "as of 2:15 PM" |
| Portfolio value | One portfolio's value over time vs. dollars put in | Line + wash, with dollars put in as a dashed step line |
| Players compared | All three personal portfolios over time | Three lines in player colors, labeled at the end |
| Race | Running total of the selected standings metric, week by week | Three lines in player colors (step lines for Wins) |
| Weekly returns | Each week's three returns | Dot plot: one row per week (newest on top), three player-colored dots on a shared % axis, winner's dot ringed |

Use Recharts for all of them; wrap each in a component under components/charts/ that takes plain data, so a chart can be swapped without touching screens.

## Screens

Five screens, each built from the cards below. There are always two weeks in play: the running week (locked) and the open week (taking picks), so This week shows both.

| Route | Card | Contents | API |
| --- | --- | --- | --- |
| / This week | Your pick (hero) | Open week's dates, lock countdown, ticker input + Submit, or your current pick with Change | GET /weeks/current, GET /tickers/{symbol}, PUT /weeks/{id}/picks/{participant\_id} |
|  | Next week's picks | Three list rows: each player's pick or a Missing badge, last-changed time | GET /weeks/current |
|  | Running now | This week, live chart + three rows (ticker, start price, latest price, return), "as of" time; after the close, the final result with Winner badge | GET /weeks/current |
| /standings | Standings (hero) | Tabs Weekly / Monthly / Overall; segmented control Sum of % / Wins / Picks value; ranked player rows with the metric | GET /standings/weekly/{week\_id}, /standings/monthly/{yyyy-mm}, /standings/overall |
|  | Race | Race chart for the selected metric and period | Same, plus the history additions below |
| /portfolios | Portfolio (hero) | Pill switcher Cole / Jon / Aditya / Shared (yours first); total value, dollars put in, gain in $ and % | GET /portfolios/{participant\_id}, /portfolios/shared |
|  | Value over time | Portfolio value chart | Same |
|  | Holdings | Rows: ticker, week picked, value, return since buy; Frozen badge with "Roll over" (outlined pill) on your own frozen positions | Same, POST /portfolios/{participant\_id}/rollovers |
|  | Players compared | Players compared chart (shown only on the player views) | All three GET /portfolios/{participant\_id} |
| /history | Weekly returns | Dot plot of every week | GET /weeks + results |
|  | Weeks | Rows newest first: dates, winner, three returns; Void and Missing badges | GET /weeks |
| /history/{week\_id} | Week detail | Each pick's start and end price, split note if any, return, missed or void | GET /weeks/{id}, GET /standings/weekly/{week\_id} |
| /rules | Rules | The game rules in plain words, kept in frontend/content/rules.md and updated whenever PLAN.md's rules change | none |

**Flows**

1. **Submit a pick:** type a ticker → inline check shows the company name or why it's not allowed → Submit → toast "Pick saved" and the row updates. If the ticker was just taken, show ticker\_taken inline and keep the field focused.
2. **Change a pick:** same field, prefilled; allowed until the lock, then the card switches to read-only with a Locked badge.
3. **Roll over a frozen position:** Roll over → modal shows the frozen cash amount and a ticker input → Confirm (primary) → toast, and the holding shows as rolled into the new stock from the next open.

The signed-in player comes from GET /me; their own rows show "You" in the meta line, and their portfolio is selected by default.

## States and errors

Every card handles its loading, empty and error states; a failed card never blanks the whole page.

| State | What the UI shows |
| --- | --- |
| Loading | Skeleton in the card's shape |
| First week not started | This week hero: "The first week opens soon" with the start date if the API has one; other screens show an empty note |
| Open week, no pick yet | Hero focuses the ticker input; your row shows Missing |
| Locked | Pick card read-only with a Locked badge |
| Missed pick | Missing badge on the row; in results, "Missed — counted as the week's worst return" in meta |
| Void week | Void badge; no winner shown |
| Awaiting prices | After the close but before finalize: "Awaiting prices" badge, latest snapshot shown as provisional |
| No live prices | If the API has no intraday snapshot, the running card shows the last close and says "Updates after the close" |
| Frozen position | Frozen badge, value shown as cash; Roll over only on your own |
| Renamed ticker | New ticker shown, old one in meta ("was FB") |
| Tie | Winner badge on every tied player |
| Network or 5xx error | Inline card message "Couldn't load — Retry" (outlined pill); keep showing the last good data if there is some |

**API error codes → messages** (shown inline under the field or in a toast, never as a raw code)

| Code | Message |
| --- | --- |
| pick\_locked | Picks for this week are locked. |
| ticker\_not\_allowed | That isn't an allowed US stock (no ETFs, funds or OTC). |
| ticker\_taken | Someone already picked that stock this week. Pick another. |
| ticker\_unknown | We couldn't find that ticker. |
| unknown\_player | Your sign-in isn't linked to a player. Ask Cole. |
| any other | Something went wrong. Try again in a minute. |

Data refreshes when a screen opens, when the tab regains focus, and every 5 minutes during market hours on This week; nothing polls faster than the backend's 15-minute snapshots.

## Tech stack and repo

A TypeScript single-page app, built to static files and served by the existing FastAPI container, so nothing new runs on the L480.

| Layer | Choice | Why |
| --- | --- | --- |
| Language | TypeScript (strict) | Typed against the API, fewer runtime surprises |
| Framework | React + Vite (current stable) | What AI tools and charting libraries know best; fast dev server |
| Routing | React Router | The six routes above |
| Data fetching | TanStack Query | Caching, refetch on focus, retry, loading and error states for free |
| API types | openapi-typescript, generated from FastAPI's /openapi.json | Frontend types always match the backend; regenerate whenever the API changes |
| Styling | Tailwind CSS, with its theme mapped to the CSS variables above | Tokens stay in one place; no ad-hoc colors |
| Charts | Recharts | Line, area, bar and scatter with custom tooltips |
| Font | @fontsource/inter | Self-hosted |
| Tests | Vitest + Testing Library; Playwright for screen checks at 375px and 1280px | Components and flows tested without a live API (mocked responses) |
| Quality | ESLint + Prettier, added to the existing CI | Same gate as the backend |

**Hosting.** The API container serves frontend/dist at / and falls back to index.html for app routes; /api/v1 stays as is. One origin means the Cloudflare Access login covers both, with no CORS setup. The Docker build gets a Node stage that builds the frontend, then copies dist into the api image. In local dev, Vite runs on port 5173 and proxies /api to the API on 8000.

```
frontend/
├── index.html
├── package.json
├── vite.config.ts           # /api proxy for dev
├── src/
│   ├── main.tsx, App.tsx    # router + query client
│   ├── styles/tokens.css    # every token from this spec
│   ├── api/                 # generated types + one typed client
│   ├── components/ui/       # Card, Button, Tabs, Badge, ListRow, ...
│   ├── components/charts/   # one file per chart
│   ├── screens/             # ThisWeek, Standings, Portfolios, History, WeekDetail, Rules
│   ├── lib/format.ts        # %, $, dates in America/New_York
│   └── lib/players.ts       # participant id → color
├── content/rules.md
└── tests/
```

The contributor rules from the backend plan apply here too: frontend/src/styles, components/ui and api/ are core (Cole reviews changes); a new screen or chart is its own branch with its own tests and CHANGELOG entry.

## Backend additions the frontend needs

The backend plan's API covers the data but not everything the screens need, so these must be built (as backend work, under PLAN.md's rules) before frontend phase F2.

| # | Addition | Needed by |
| --- | --- | --- |
| 1 | GET /me: the signed-in player (id, name, display\_name), from the Access email or DEV\_USER\_EMAIL | Every screen ("You", default portfolio) |
| 2 | GET /weeks/current returns both the running week and the open week: dates, status, lock\_at, each pick with updated\_at, and for running picks the start price, latest price, return and its as\_of time (null when there is no snapshot) | This week |
| 3 | GET /weeks includes each week's results (returns, winners, missed, void) so History takes one call | History |
| 4 | Portfolio endpoints return a time series (date, value, dollars put in) and holdings with status (active, frozen, rolled), previous ticker if renamed, and the frozen cash amount | Portfolios |
| 5 | Standings series: running totals per player per week for each metric, e.g. GET /standings/series?metric=sum\_pct&period=overall | Race chart |
| 6 | A separate ticker\_unknown error code (ticker doesn't exist) apart from ticker\_not\_allowed (exists but is an ETF, fund or OTC) | Ticker input |
| 7 | FastAPI serves frontend/dist at / with an index.html fallback for app routes, and the Dockerfile gets a Node build stage | Deployment |

Every response keeps typed Pydantic models so the generated frontend types stay accurate.

## Build phases

Seven phases, one at a time, each ending with passing tests, a CHANGELOG entry and manual test steps at phone and desktop width.

| # | Phase | Done when |
| --- | --- | --- |
| F0 | Setup: frontend/ scaffold, TypeScript strict, Tailwind with tokens.css, Inter, ESLint/Prettier in CI, Vite proxy, generated API types | npm run build and lint pass in CI; a blank page renders with the canvas color and Inter |
| F1 | Design system: every component in components/ui plus a /dev/ui page showing each one in every state (dev builds only) | Every component appears on /dev/ui at 375px and 1280px; keyboard focus visible on all interactive ones |
| F2 | App shell + routing: nav on desktop, top bar on tablet, bottom tabs on phone, all six routes with placeholder cards, GET /me wired | Each route loads at all three widths; active nav state correct; "You" resolves |
| F3 | This week: pick card with ticker check, submit and change, next week's picks, running-now card with live chart, countdown, all states and error messages | Tests cover submit, change, locked, ticker\_taken, ticker\_not\_allowed, ticker\_unknown, no live prices; a pick made in the UI shows up in GET /weeks/current |
| F4 | Standings: tabs, metric segmented control, ranked rows, Race chart | A seeded 5-week history shows the same numbers as the API for all three metrics and periods |
| F5 | Portfolios: switcher, value chart, holdings with frozen/renamed states, roll over flow, Players compared | Seeded data with a frozen position: roll over works end to end and the holding updates |
| F6 | History + week detail + rules page; final pass on loading, empty and error states; deploy | Friends use every screen on their phones through Access; Playwright screenshots at 375px and 1280px reviewed by Cole |

## Decisions to confirm and out of scope

These defaults were chosen so building can start; Cole can change any of them before F0.

- [ ] React + Vite + TypeScript, served by the FastAPI container (not a separate frontend container)
- [ ] Player colors: Cole blue, Jon amber, Aditya violet
- [ ] Bottom tab bar on phones instead of a hamburger menu
- [ ] Light mode only for v1
- [ ] Backend additions 1–7 get added to PLAN.md as a backend phase before frontend work starts

**Out of scope for v1:** ~~dark mode~~ (added Dec 4, 2026; see "Dark mode" below), accounts or settings pages, push notifications or reminders, chat or comments, editing past weeks from the UI, admin screens (admin stays in cli.py), and installing as a phone app.

## Quick v1 build (Dec 3, 2026)

Cole asked for a quick, simple frontend built in one go from this spec ("take liberties as long as it looks good, works, and doesn't break the build"), instead of phases F0–F6. What was built, and where it differs from the spec above:

**Built:** all six routes (This week, Standings, Portfolios, History, Week detail, Rules) at phone, tablet and desktop widths; the tokens, Inter, and the components (Card, buttons, Tabs, Segmented control, List row, Return value, Badge, Ticker input, Countdown, Skeleton, Toast, Modal); the pick flow (check after 300 ms, submit, change, taken/not-allowed messages); the roll-over flow; the "This week, live" bars and the "Weekly returns" dot plot; loading, empty and error states, and a "sign-in expired → Reload" state when Access redirects.

**Backend additions built:** #1 `GET /me`; a smaller #2, `GET /weeks/running` (the locked week with each pick's start price, latest price, return so far and as-of time; `/weeks/current` is unchanged); #7 serving `frontend/dist` from the api with an index.html fallback, and a Node stage in the Dockerfile.

**Deviations (liberties taken):**

| Spec | v1 | Why |
| --- | --- | --- |
| Tailwind mapped to tokens | Plain CSS (`src/styles/app.css`) using only the token variables | Fewer moving parts; same tokens |
| Recharts | Two hand-made charts (CSS bars, SVG dot plot) | Only two charts needed so far; smaller bundle |
| openapi-typescript | Hand-written types in `src/api/types.ts` | Small API; regenerate later if it grows |
| ESLint + Prettier | `tsc --noEmit` (strict) + Vitest in CI | Quick v1 |
| Ticker input shows the company name | Shows "NVDA on NASDAQ · allowed" | Tiingo's ticker list has no names; fetching each would cost API calls |
| ticker\_unknown vs ticker\_not\_allowed (#6) | One message covers both | securities holds only allowed stocks, so the backend can't tell them apart yet |
| Value over time, Players compared, Race charts (#4, #5) | Players compared as a ranked list of current values; no time-series charts | Need backend time series; left for later |
| GET /weeks with results (#3) | History calls /standings/weekly/{id} per finished week | Fine at this size |
| /dev/ui page, Playwright in CI | Not built; screens were checked by hand at 375 and 1280 px | Quick v1 |

Percent of a gain (gain ÷ dollars put in) is computed in the browser for display; every return, winner and standing still comes from the API.

## Research section (R2, Dec 4, 2026)

Screens for context/RESEARCH_PLAN.md, built from the same tokens and components. No new colors, sizes or shadows.

- **Nav:** a "Research" group in the desktop nav (Stocks), "Research" in the tablet top bar, and a fifth tab on the phone tab bar (the spec had four).
- **/research:** a "Find a stock" card (search, 250 ms after typing stops; Enter opens the top hit or the typed ticker) and the shared "Recently viewed" list (who looked last, and when).
- **/research/:ticker:** the header (logo, name, price, today's change, Allowed / Not allowed badge, market cap, site), then Key stats (52-week range bar, period returns, ratios, quarterly EPS columns), Analysts & earnings (next report date, flagged when it falls in the running week or the week being picked for; buy/hold/sell bars by month; last 4 reports as rows), News this week, Similar companies, Insider trades and SEC filings. Long lists show 5–6 rows with "Show all". The sections load only after the header finds the stock, so a typo costs one Finnhub call.
- **States:** every card has skeleton, error (with Retry) and empty states. A `stale` answer shows an "Out of date" badge with its time in the card header. Research error codes have plain messages in `lib/format.ts`.
- **Charts** (`components/charts/ResearchCharts.tsx`): RangeBar, RecBars (buy in --gain, hold in --border, sell in --loss, each with a text label and legend), EpsBars (--accent columns around a zero line, values printed under each column).
- **Market (R3, `/research/market`):** a "US market" card with a status Badge (Open = good, Pre-market and After hours = info, Holiday = warn, Closed = neutral) and a line of detail, then "Top headlines" (10, then "Show all"). Refreshes every minute.
- **Calendar (R3, `/research/calendar`):** a segmented Earnings | IPOs control in the page head and pill tabs This week / Next week / Week after, with the week's dates and a "Running now" or "Picks open" badge when it's the game's running or picking week. Both choices live in the URL (`?show=ipo&week=1`). Earnings: one card per day (count on the right), sub-headed Before the open / During the day / After the close / Time not given; each row opens the stock page and shows the EPS estimate on the right and revenue estimate under the name; 8 per group, then "Show all". IPOs: one card of rows (name; ticker, exchange, day, shares; price or range; status). IPO rows don't link: most aren't listed yet.
- **Research tabs:** below 1024 px (no side nav) the Research pages start with Stocks / Market / Calendar pills (`.tabs` styled links). The desktop nav lists all three; Stocks stays lit on stock pages. Two new icons: market (pulse line) and calendar (calendar with a dot).
- **Game links (R4):** on This week, the picks list and Running now rows open the pick's stock page, and your pick shows "Research AVGO" (`.text-link`: underlined in the body color, since --accent on 13 px text is below 4.5:1). A week's page under History links its rows the same way. An info Badge "Earnings Thu" sits next to a pick whose company reports while the week's prices are moving (the tooltip gives the day and hour); your pick and the pick form's hint say it in words. Portfolios is unchanged.
- **Watchlist (R5):** a Watch button (primary) at the right of the stock page's header; once added it reads "Watching" (plain, `aria-pressed`) and a tap removes it, with a toast either way. On `/research`, "Your watchlist" sits beside "Find a stock" (below it on the phone), with "2 of 25" on the right; each row: ticker with the earnings badge for this game week, name, price and today's change. Recently viewed moves below, full width.
- **R7, stock page:** a full-width **Financials** card after Key stats / Analysts: pill tabs FY26 / FY25 / ..., a kv-grid of the year's numbers (growths as Return, margins as plain percents), "Revenue by fiscal year" columns (ColumnBars, --accent, values under each), and a meta line naming the report. The **Insiders** card (was Insider trades) starts with "Buying vs selling, by month": columns on a fixed −100..100 scale (buying --accent, selling --loss, no value row; each column's title and the aria label give the numbers) and a meta summary, then "Latest trades". The header's price, change and time follow live trades, with an info Badge "Live" and "Last trade 11:15 AM ET" in the detail line.
- **R7, elsewhere:** watchlist rows follow live trades too; the card's right label reads "Live · 3 of 25". Portfolios holdings (not frozen ones) and Standings' weekly result rows (not missed picks) are links to the stock page, like This week's.
- **Pick from your watchlist (R6):** below the pick form's hint, a micro label "From your watchlist" and a wrapping row of `.btn small` buttons ("NVDA · Earnings Wed"). Taken stocks and your current pick are disabled (the existing disabled style). Empty list: one meta line with a `.text-link` to Research.
- **Liberties:** past earnings are rows (actual vs expected, surprise %) instead of the dot chart in the plan, because rows read better at 375 px. Outside links (news, filings, company site) open in a new tab, and only http(s) links are shown.

## Polish pass (Dec 4, 2026)

Cole asked for "90% calm, 10% delightful": keep the look, add depth, motion and small details to what already exists (no new cards or colors). This section **replaces two earlier rules**: cards are no longer strictly flat (they get a faint resting shadow and lift on hover), and Inter is no longer the only face (a system monospace for tickers and countdowns). Everything else above still holds.

**New tokens** (tokens.css): `--border-strong` (hover borders), `--ink-raised` (top of the primary button's gradient), `--accent-soft` and `--accent-glow` (10% and 6% --accent, for icon chips and hero glows), `--canvas-glass` / `--surface-glass` (translucent bars), `--shadow-card`, `--shadow-card-hover`, `--shadow-button`, `--highlight-inset`, `--font-mono` (system stack, nothing downloaded), `--ease-out`, `--ease-press`.

| Area | What changed |
| --- | --- |
| Depth | Cards: 1px border plus `--shadow-card`; on hover (mouse only) they rise 1px with `--shadow-card-hover`. A faint accent glow at the top of the canvas. |
| Hero card | `Card hero` (This week's Your pick, a portfolio's value, a stock's header): a soft accent glow in the top-right corner. One per screen. |
| Glass | Tablet top bar and phone tab bar are translucent with a blur; the modal backdrop blurs. Cards stay solid. |
| Nav | Desktop nav icons sit in round chips; the active link is a raised white pill with its icon in --accent on --accent-soft. Phone tab bar: active icon in --accent. |
| Buttons | Primary: subtle top-to-bottom gradient and inner highlight. Outlined: hairline shadow, darker border on hover. All press to 97% scale. |
| Tabs | Tabs and the segmented control get a pill that slides to the selected option (falls back to the old per-button background). |
| Numbers | `CountUp`: hero numbers (portfolio value, a stock's price, their returns) count up on load and glide when they change. The resting text is always the API value formatted as before; screen readers get only that. |
| Type | Page title 600 weight (24px from 768px); hero number 32px, 40px from 768px. Monospace for ticker monograms, the ticker input and countdowns. |
| Badges | Hairline inner ring in their own color. `Badge pulse` adds a slow dot (the stock page's "Live"). |
| Rows | Linked rows get a soft wash on hover; their avatar or monogram grows slightly. Avatars have a white ring; monograms a hairline border. |
| Motion | Page head and top-level blocks rise in with a 60ms stagger; modals slide up (phone) or pop in (desktop); toasts fade out. Charts draw in: live bars grow from the zero line, weekly dots pop in row by row (hovering a week highlights its row), EPS / revenue / insider columns grow, analyst and 52-week bars sweep in. |
| Loading and empty | Skeletons shimmer instead of pulsing. Empty states show a small dashed ring with a spark icon beside the message. |

Reduced motion turns all of it off (the existing `prefers-reduced-motion` rule), and `CountUp` shows the final number at once. `Modal` now renders into `<body>` through a portal, because a lifted card's transform would otherwise trap the fixed overlay.

## Dark mode (Dec 4, 2026)

Cole asked for it after the polish pass (it was out of scope for v1). It follows the device's setting by default, and a switch pins Light or Dark.

- **Tokens:** every color token in tokens.css is `light-dark(light, dark)`, picked by `color-scheme`. `<html data-theme="light|dark">` pins one; no attribute follows the system. Components didn't change: they already used only tokens. New tokens: `--on-ink` (text on --ink, since the primary button flips to a light pill in dark), `--scrim` (modal backdrop), `--logo-bg` (company logos keep a light tile, since they're drawn for white), `--shadow-press`, `--shadow-inset`.
- **Dark palette:** canvas #0B0D10, surface #15181D, border #262A31, divider #1D2127, active pill #242930, text #E8EAED, muted #9AA1AB, ink #EEF0F2; accent #60A5FA, gain #4ADE80, loss #F87171; badge backgrounds are 13-14% tints with light text (#7DD3FC info, #FDBA74 warn). In dark mode, cards also get a 4% white top highlight, and shadows are deeper.
- **Contrast** on the dark surface: text 14.8:1, muted 6.8, gain 10.2, loss 6.4, accent 7.0, badge text 10.5+. Player colors stay the same in both themes (white letters 5.0+; dots and bars 3.1-3.5:1 against the surface, above the 3:1 needed for graphics).
- **Switch:** `ThemeSwitch` (components/ui) cycles System → Light → Dark, saved in localStorage (`jongstocken-theme`; System removes it). Desktop: at the bottom of the side nav, above "Signed in", with its label. Tablet: at the right of the top bar with its label. Phone: an icon-only 44px button in the top bar beside Rules.
- **No flash:** a small inline script in index.html applies the saved choice and the phone's status-bar color (`theme-color`) before first paint; `lib/theme.ts` keeps `theme-color` in step afterwards, including when the system setting changes.

## Market strip (Dec 4, 2026)

Cole asked for index updates at the top of the site "kinda like the Wall Street Journal". `components/MarketStrip.tsx`, rendered by the layout on every page. No new tokens.

- **Place:** a full-width bar under the top bar (phone, tablet) or across the top of the content beside the side nav (desktop). It scrolls with the page; it isn't sticky. `--surface-glass` with a bottom `--border`, like the top bar.
- **Items:** S&P 500, Dow, Nasdaq, Crude oil, split by short hairlines, each on one line at every width: label (13px semibold), change (13px `Return`, arrow + sign, so it's never color-only), then the ETF and its price in muted 12px ("SPY $729.83", ticker in mono). A tooltip and the aria label say it's tracked by the ETF and the price is the ETF's.
- **Ticker scroll** (Cole asked, so names aren't cut off): the items slide left slowly (about 25 px a second, 80 s per loop) and fade in and out at the bar's edges (a mask, not a cut). They're drawn four times and the track moves by half, so the loop has no seam or gap even at 1920 px. Hover or keyboard focus pauses it. Copies after the first are `aria-hidden` and `inert`. Under reduced motion it doesn't move: one copy, scrollable by hand.
- **Status** at the right (tablet and up): a pulsing "Live" dot in the info color while trades come in, otherwise "As of 2:39 PM ET".
- **Motion:** the bar fades in and scrolls; a live trade flashes the ETF price with `--accent-soft` for 0.9 s. All off under reduced motion.
- **States:** skeleton bars while loading (same height, so nothing jumps); on any error the bar isn't rendered. Each item links to the ETF's stock page.

## The Wheel (Dec 4, 2026)

Screens for context/WHEEL_PLAN.md W3: a random-stock benchmark beside the game. It never wins or ranks, so it's never styled like a player: one muted color and dashed reference marks.

- **Token:** `--wheel` #64748b, the same in both themes, like the player colors (white on it 4.7:1; against the dark surface 3.7:1, above the 3:1 for graphics). Used for its avatar, its dashed ticks and nothing else.
- **Name:** `WHEEL_NAME` ("The Wheel") and `WHEEL_REF` ("the Wheel", mid-sentence) in `src/lib/wheel.ts`. A nickname is a change to those two lines.
- **Pieces** (`components/WheelParts.tsx`): `WheelAvatar` (a wheel icon on `--wheel`, the size of a player avatar), `WheelTick` (a 14 px dashed `--wheel` line for legends and reference lines), `LostBadge` (warn Badge "Lost to the Wheel"; beat and tied are words in the meta line, so the tag stands out), `WheelRow` (its stock and result in a week). `.wheel-ref` is a muted reference line under a list, with a dashed top border.
- **This week:** a Wheel card under the picks (left column with Picks on desktop, between Picks and Running on the phone). Its stock as a Row (start → latest, return so far, "so far"), then `.vs-list`: each player's color dot, name and a Badge Ahead (good) / Behind (warn) / Level (neutral). The footer says it's provisional and gives the next spin.
- **Standings:** "vs the Wheel" card above the Overall and Monthly tables. Rows: Avatar, name (+ warn "Losing to the Wheel" when lost > beat), "You · 2–0–0 in 2 weeks"; value = edge as a Return, sub = "your sum vs its sum". The card head says "Beat–lost–tied · edge"; the footer explains the edge. The Sum of % table ends with a `.wheel-ref` line ("for reference, not ranked"); Wins and Picks value don't show one.
- **History:** the dot plot draws the Wheel's return as a short dashed vertical tick (never a dot, so it can't be read as a fourth player), with a legend entry.
- **Portfolios:** (W3) "The Wheel" was the last tab, after Shared; since W4 its portfolio is on `/wheel` and Players compared links there. A stopped stock gets a warn "Cash" badge (players' say "Frozen", since only they can roll over).

## The Wheel page and slot machine (W4, Dec 4, 2026)

Cole asked for "a casino-like slot machine" on the Wheel's page. It's the one playful thing in the app, so it stays inside one card and uses its own two tokens.

- **New tokens:** `--jackpot` (light #d97706, dark #fbbf24) and `--jackpot-soft` (14-16%), for the machine's lights, payline and lever knob only. Decoration, never data: a gain is still --gain.
- **Machine** (`components/SlotMachine.tsx`): a --wheel body (gradient, inner highlight, soft drop shadow), a row of 11 --jackpot bulbs, a dark window with three reels (each a --surface column with inner shadows top and bottom) and a --jackpot payline over the middle row. Tickers in --font-mono, 19 px (24 px from 768 px), 52 px rows. From 768 px a lever stands at the right (a steel stick and a --jackpot knob that drops when pulled); on phones the button does it all.
- **Motion:** each reel scrolls 16, 22 and 28 tickers with a 2 px blur that clears as it slows, stopping at 1.5 s, 2.05 s and 2.6 s with a small settle past the line. Bulbs pulse slowly at rest, chase while spinning and flash six times on the win; the payline glows. Reduced motion: the reels show the result at once and nothing blinks.
- **Page `/wheel`:** hero card "This week's spin" or "Just for fun" (badges This week / Doesn't count), the machine, a caption ("1 of 6,231 stocks nobody picked"), the primary "Pull the lever" button and an outlined "Back to this week's". Side card (8/4 split): "The Wheel landed on" / "You pulled": logo or monogram, name, ticker · exchange, a two-column kv grid (price, today, market cap, industry; this week so far and landed time for the week's stock), "Research X", and a warn "Picked by Jon" badge on a taken pull. A skeleton while the reels spin, so the details never give the stock away early. Under it, halves: "vs the Wheel" (overall) and "Its portfolio" (value, gain, holdings).
- **Nav:** "The Wheel" with a wheel icon (`Icons.wheel`) at the end of the Game group and in the tablet bar; on phones a top-bar text link beside Rules, since the bottom bar keeps five tabs.
- **Roulette** (switch: a segmented "Slots | Roulette" control in the page head; the button reads "Spin the wheel"): a 320 px max wheel. Static: a dark wood rim (`--roulette-rim`, #3f2a1d light / #2a1c13 dark) with a --jackpot edge, a --surface ball track with 8 --jackpot diamonds. Turning: 37 pockets alternating `--roulette-red` #b91c1c and `--roulette-black` #1f2937 (the zero pocket is --wheel) with thin --jackpot frets, a --wheel cone with four --jackpot spokes. A white ball (radial gradient). The hub (30%, --jackpot ring) shows "?" pulsing while it spins, then the ticker pops in (mono, 6.5cqw) and the hub glows. Motion: 4.6 s; the wheel eases out over 3+ turns, the ball runs the other way 4–5 turns, drops into its pocket at 58–70% and bounces twice. Reduced motion: no spin. These three tokens are decoration only, like --jackpot.

## The Wildcard (WC3, Dec 18, 2026)

Screens for context/WILDCARD_PLAN.md WC3: an optional side game beside the pick. Nothing new in the design system except one icon: no new colors, sizes or shadows.

- **Name:** `WILDCARD_NAME` ("Wildcard") in `src/lib/wildcard.ts`.
- **Icon:** `Icons.wildcard`, a playing card with a star (same 1.75 px stroke as the others). Used in the nav only.
- **Pieces** (`components/WildcardParts.tsx`): `StatusBadge` (Drawing soon neutral, Open / Running info, Awaiting prices warn, Final good), `WildcardPickRows` (Monogram, ticker + name, "what Finnhub said · Changed …", value "Wager 3"), `WildcardPlaceRows` (`.rank` place or "–", Monogram, ticker + name, a neutral "Not entered" Badge when out; meta "Wager 3 · prices"; value = return so far, or once scored the points in --gain / --loss with "1st · +3.00%" under it).
- **This week:** a Wildcard card under the Wheel's in the left column (on phones after it). Hidden until a rule is drawn. The rule as a `.micro` "This week's rule" over a `.strong` label and a meta line. Your Wildcard: the same `.input` + `.hint` as the pick form (good/bad tone, "Checking…"), a `.micro` "Wager" over a segmented Tabs 0–5 and a meta line with the stake ("Win 3 if 1st, lose 3 if last"), a primary "Enter the Wildcard" / "Save" button. Saved: `.hero-num` ticker, the wager and stake, a "Change" button, like the pick. Then `.micro` "Everyone's Wildcards" and rows; then, when a week is running, a `.micro` "Running · dates · rule" and places so far. Footer: one meta line and a "Season table" text link.
- **Page `/wildcard`:** page head with a season Tabs (only when there are two or more seasons). Cards: "Wildcard points · 2026" (ranked rows, points signed in --gain / --loss, a good "Leader" Badge when 1st has points), "Regular points · 2026" (ranked rows, plain points) with a note that they're never added, and "Weeks · 2026" (newest first; each week's rule and "Cole +3 (wager 3) · Jon −5 (wager 5)", linking to the week).
- **Week detail:** a Wildcard card under the Wheel's, titled with the rule, with the StatusBadge.
- **Standings:** a muted line under everything with a text link to the Wildcard page.

