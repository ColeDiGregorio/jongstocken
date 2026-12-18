# Jongstocken — Frontend Redesign Plan v2 ("Modern Financial Broadsheet")

2026-12-18 · @Cole · Status: **Design direction locked in; ready to build phase-by-phase.**

This document is the complete, self-contained specification for redesigning the Jongstocken frontend across desktop and mobile. A new AI session reading [RULES.md](RULES.md), [PLAN.md](PLAN.md), and this file has everything needed to implement the redesign cleanly without changing any backend rules, scoring, or API contracts.

---

## 1. Design Thesis & Anti-AI Guardrails

Jongstocken is a private 3-friend weekly stock-picking game (Cole, Jon, Aditya) with real stakes (\$1/pick held forever), a silent random-stock benchmark (The Wheel), a weekly Wildcard wager side game, and a Finnhub research desk.

The v1 UI ([DESIGN.md](DESIGN.md)) used generic SaaS defaults (`Inter`, 14px rounded cards, soft blue radial glows, frosted glass bars, a 232px left sidebar, and overflowed phone top-bar links). **v2 replaces that with a Modern Financial Broadsheet** — combining the editorial authority of the *Financial Times* and *WSJ* box scores with tactile Braun-style mechanical controls and modern thumb-zone ergonomics.

### Hard Rules (Never Regress Into Generic AI UI)
1. **No `Inter` or `Roboto`.** Use the locked 3-voice typography stack below (Warm Literary serif + clean humanist sans + tabular mono).
2. **No floating rounded cards or drop-shadow boxes.** Structure comes from **sharp 1px editorial rules**, hairline column dividers, and warm surface steps (`--bg`, `--surface`, `--band`) — not `14px` card corners or glowing radial blurs.
3. **No frosted glassmorphism** on nav bars or cards.
4. **No left sidebar on desktop.** Desktop uses a full-width **Top Newspaper Masthead** + `⌘K` Quick Jump so content gets full broadsheet width.
5. **No orphaned text links in the phone top bar.** Phone uses a clean **4-tab bottom bar** (`Today` · `Standings` · `Research` · `Wildcard`) + a thumb-zone **Pick/Wildcard Bottom Sheet**.
6. **Color is earned, not decorative.** 90% warm paper/charcoal + ink; **FT Claret** is reserved for primary CTAs, active indicators, and urgent alerts (`LOCKS`, `EARNINGS`, `MISSING`). Gains/losses use muted editorial teal and brick red.
7. **Zero backend or game-rule changes.** The frontend stays strictly a client of `/api/v1` (all scoring, returns, winners, Wheel benchmark draws, and Wildcard validation remain server-side per [RULES.md](RULES.md)).

---

## 2. Locked-In Decisions

| ID | Decision | Rationale |
| --- | --- | --- |
| **RD-D1** | **Aesthetic: Modern Financial Broadsheet** — FT Salmon Paper light mode (`#FAF1E6`) paired with Warm Charcoal dark mode (`#161412`), keeping the existing `System → Light → Dark` theme switch. | Breaks completely from sterile white/slate SaaS templates while remaining warm, calm, and legible day or night. |
| **RD-D2** | **Typography: Warm Literary (3-Voice Stack)** — Self-hosted `@fontsource-variable/fraunces` (editorial display serif), `@fontsource-variable/source-sans-3` (clean UI controls & body), and `@fontsource/ibm-plex-mono` (tickers, prices, %, countdowns). Zero Google Fonts CDN calls. | Pure serif feels stuffy; pure sans feels generic. Serif headlines + clean sans controls + tabular mono digits give editorial soul with modern scan speed. |
| **RD-D3** | **Buttons: Tactile Keycap** — `6px` radius, crisp `1px` border, beveled top inner highlight, and physical `3px` bottom shadow that compresses (`translateY(2px)`) on press. | Replaces dull flat rectangles with satisfying physical weight (Braun / Teenage Engineering meets print). |
| **RD-D4** | **Desktop Shell: Top Newspaper Masthead + `⌘K` Quick Jump** — Replaces the 232px left sidebar completely. Full-width edition bar (date, live market tape, countdown), masthead title + horizontal nav links, and global `⌘K` ticker/route command modal. | Makes desktop feel like real financial editorial software instead of stretched mobile cards. |
| **RD-D5** | **Phone Shell: 4-Tab Bottom Bar + Thumb-Zone Pick Sheet** — Bottom tabs: `Today` (`/`), `Standings` (`/standings`, with sub-tabs for Standings / Portfolios / History), `Research` (`/research`, with sub-tabs for Stocks / Market / Calendar), `Wildcard` (`/wildcard`). Minimum `48px` touch targets on all rows and tabs. | Eliminates the cramped phone top-bar link overflow and puts frequent weekly actions directly in the thumb zone. |
| **RD-D6** | **Hide The Wheel Tab & Spinner (Keep Its Game Stake)** — Remove The Wheel from all navigation menus and retire the `/wheel` slot machine & roulette UI (`SlotMachine.tsx`, `RouletteWheel.tsx`, `screens/Wheel.tsx`). Redirect `/wheel` → `/` cleanly. **Backend `wheel_picks`, `spin_wheel`, `score_wheel`, and `/api/v1/wheel/*` stay untouched.** The Wheel remains visible inline as a silent benchmark on `Today`, `Standings`, `History`, and read-only on `Portfolios`. | Cole wants the Wheel to keep picking stocks and acting as a real benchmark stake in the game, without needing a dedicated tab or casino spinner. This also frees up a direct top-level `Wildcard` tab on phones. |
| **RD-D7** | **Meaningful Research Charts Only (Pure CSS/SVG)** — Keep zero heavy chart libraries. Upgrade Research visualizations to match real Finnhub data: 52-Week Price Range Gauge with pin, paired Actual-vs-Estimate Quarterly EPS bars (clickable quarters), Annual Revenue bars with YoY labels, Insider MSPR zero-centered bars, and Wall St Consensus stacked bar. No fake intraday price chart. | Finnhub's free tier provides fundamentals & live quotes, not intraday candle history; charts must honestly represent real API data. |
| **RD-D8** | **Diverging Live Race Chart with Wheel Reference Line** — On `Today`, show each player's live return on a zero-centered horizontal bar chart with a vertical dashed reference line marking The Wheel's return across all three rows. | Makes the 3-way race and "ahead/behind the Wheel" legible in under 1 second. |
| **RD-D9** | **Master-Detail Split Panes on Desktop** — Desktop `Research` keeps the live Watchlist pinned on the left and the Stock Tearsheet on the right (with 1-click "Pick for Next Week"). Desktop `History` keeps the dot plot + weeks archive on the left and the selected Week Detail on the right. | Eliminates full-page back-and-forth bouncing on computer screens while preserving crisp drill-down views on phones. |
| **RD-D10** | **Rules Placement** — `/rules` stays a full editorial reading page (`68ch` measure) linked from the desktop masthead utility bar / footer colophon and a clean header icon/link on phone (never taking a bottom tab). | Infrequently visited reference page; stays 1 tap away without crowding core navigation. |

---

## 3. Design System & Tokens (`frontend/src/styles/tokens.css`)

Every color uses CSS `light-dark(light, dark)` driven by `color-scheme` and `<html data-theme="light|dark">` (preserving the existing no-flash boot script in `frontend/index.html` and `localStorage` key `jongstocken-theme`). Update `index.html`'s `theme-color` meta values to `#FAF1E6` (light) and `#161412` (dark).

### Color Tokens

| Token | Light (FT Salmon Paper) | Dark (Warm Charcoal) | Usage |
| --- | --- | --- | --- |
| `--canvas` | `#FAF1E6` | `#161412` | Page background (newsprint / espresso charcoal) |
| `--surface` | `#FFF9F2` | `#1E1B18` | Elevated ledger panels, inputs, sheets, modals |
| `--band` | `#F3E5D4` | `#26221E` | Market tape ribbon, colophon footer, bar tracks, active row highlight |
| `--text` | `#1B1917` | `#F2ECE3` | Primary ink (never pure `#000` or `#FFF` in dark mode) |
| `--text-muted` | `#6B6258` | `#9E9488` | Micro-labels, subtitles, timestamps, axis ticks |
| `--rule` | `#D6C7B6` | `#35302A` | Standard 1px horizontal/vertical editorial rules & panel outlines |
| `--rule-strong` | `#1B1917` | `#D6C7B6` | Masthead bottom border (`2px`), hero panel frames, zero baselines |
| `--claret` | `#990033` | `#E26D7A` | Primary keycap CTA fill, active tab indicator, urgent tags (`EARNINGS`, `LOCKS`) |
| `--claret-dark` | `#630021` | `#9B3A46` | Keycap 3px bottom edge shadow & border on primary buttons |
| `--claret-soft` | `rgba(153, 0, 51, 0.09)` | `rgba(226, 109, 122, 0.15)` | Urgent badge background (`EARNINGS THU`, lock pill) |
| `--gain` | `#0D7680` | `#4FD1C5` | Positive returns, Buy consensus, Allowed badge text, live status dot |
| `--gain-bg` | `rgba(13, 118, 128, 0.12)` | `rgba(79, 209, 197, 0.14)` | Winner / Leader / Beat / Allowed badge fill |
| `--loss` | `#B91C1C` | `#F87171` | Negative returns, Miss / Sell bars |
| `--loss-bg` | `rgba(185, 28, 28, 0.10)` | `rgba(248, 113, 113, 0.14)` | Loss / Miss badge fill |
| `--warn` | `#9A3412` | `#FDBA74` | Frozen, Missing, Awaiting prices, Losing to the Wheel text |
| `--warn-bg` | `rgba(217, 119, 6, 0.14)` | `rgba(251, 146, 60, 0.15)` | Attention badge fill |
| `--key-shadow` | `#C6B6A3` | `#090807` | 2px bottom mechanical shadow for secondary & chip keycaps |
| `--hover` | `rgba(27, 25, 23, 0.045)` | `rgba(242, 236, 227, 0.055)` | Subtle row hover wash |
| `--scrim` | `rgba(27, 25, 23, 0.45)` | `rgba(0, 0, 0, 0.68)` | Modal, command palette, and phone bottom-sheet backdrop |
| `--logo-bg` | `#FFFFFF` | `#F1EFEA` | Company logo tile background |
| `--tick-up` | `rgba(13, 118, 128, 0.24)` | `rgba(79, 209, 197, 0.28)` | 700ms live quote uptick flash |
| `--tick-down` | `rgba(185, 28, 28, 0.22)` | `rgba(248, 113, 113, 0.26)` | 700ms live quote downtick flash |

**Player & Benchmark Tokens (Unchanged identity mapping by participant id in `src/lib/players.ts`):**
- `--player-cole`: `#2563EB`
- `--player-jon`: `#B45309`
- `--player-aditya`: `#7C3AED`
- `--wheel`: `light-dark(#64748B, #8B9BB0)` (dashed lines, ticks, and muted benchmark rows only — never a player dot)

*(Retired tokens: `--jackpot`, `--jackpot-soft`, `--roulette-red`, `--roulette-black`, `--roulette-rim`, `--accent-glow`, `--canvas-glass`, `--surface-glass` are removed.)*

### Typography (3-Voice Warm Literary Stack)

Install and self-host in `frontend/package.json` (removing `@fontsource-variable/inter`):
- `@fontsource-variable/fraunces` (or `@fontsource/fraunces`) → `--font-display: "Fraunces Variable", Fraunces, Palatino, "Palatino Linotype", Georgia, serif;`
- `@fontsource-variable/source-sans-3` → `--font-ui: "Source Sans 3 Variable", "Source Sans 3", Optima, -apple-system, BlinkMacSystemFont, sans-serif;`
- `@fontsource/ibm-plex-mono` (weights 400, 500, 600, 700) → `--font-mono: "IBM Plex Mono", "SF Mono", ui-monospace, Menlo, Consolas, monospace;`

| Role | Font | Size / Weight | Tracking | Used for |
| --- | --- | --- | --- | --- |
| Masthead brand | `--font-display` | `28px` desktop / `20px` phone · `700` | `-0.015em` | `Jongstocken` masthead title |
| Dynamic Headline / Page Title | `--font-display` | `24–28px` desktop / `20px` phone · `700` | `-0.01em` | Front-page race headline, screen titles, company names |
| Section Heading | `--font-display` | `18–20px` · `700` | `-0.01em` | Panel titles, Wildcard rule quote |
| Micro-Kicker | `--font-mono` | `10–11px` · `600`, ALL CAPS | `+0.08em` | `WEEK 03 RUNNING`, `OFFICIAL LEAGUE TABLE`, `YOUR PICK` |
| UI Body / Controls | `--font-ui` | `14px` · `400/600` | `0` | Buttons, tabs, row titles, descriptions, forms |
| Meta / Subtitles | `--font-mono` or `--font-ui` | `12px` · `400/500` | `0` | Dates, prices `start → now`, footnotes |
| Hero / Tabular Figures | `--font-mono` | `24–32px` (hero) / `13–15px` (rows) · `700` | `-0.01em` | Tickers, returns, portfolio totals, countdowns (`font-variant-numeric: tabular-nums`) |

### Geometry & Rules
- **Panels / Containers:** `border-radius: 0px` (or `2px` max), `1px solid var(--rule)` (or `--rule-strong` for primary focus panels). No soft card drop shadows.
- **Columns & Lists:** Separate sections with full-height `1px solid var(--rule)` vertical dividers on desktop and `1px` horizontal rules between rows (dashed `var(--wheel)` line above benchmark rows).
- **Spacing Scale:** `4, 8, 12, 16, 20, 24, 32px`. Desktop max content width `1320px`, outer horizontal padding `24px`. Phone side padding `16px`.

### Tactile Keycap Button Recipe
All interactive buttons, segmented switches, and wager chips use the Tactile Keycap language:

```css
/* Primary CTA (Claret keycap, 1 main CTA per screen/panel) */
.btn-primary {
  background: var(--claret);
  color: #ffffff;
  border: 1px solid var(--claret-dark);
  border-radius: 6px;
  min-height: 38px; /* 44px on < 768px */
  box-shadow: 0 3px 0 var(--claret-dark), inset 0 1px 0 rgba(255, 255, 255, 0.28);
  transition: transform 80ms ease, box-shadow 80ms ease, filter 120ms ease;
}
.btn-primary:hover { filter: brightness(1.06); }
.btn-primary:active {
  transform: translateY(2px);
  box-shadow: 0 1px 0 var(--claret-dark);
}

/* Secondary / Outlined keycap */
.btn-secondary {
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--rule);
  border-radius: 6px;
  min-height: 38px; /* 44px on < 768px */
  box-shadow: 0 2px 0 var(--key-shadow), inset 0 1px 0 rgba(255, 255, 255, 0.35);
  transition: transform 80ms ease, box-shadow 80ms ease, border-color 120ms ease;
}
.btn-secondary:hover { border-color: var(--rule-strong); }
.btn-secondary:active {
  transform: translateY(2px);
  box-shadow: 0 0 0 var(--key-shadow);
}

/* Segmented / Chip / Wager keycap */
.btn-chip {
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--rule);
  border-radius: 6px;
  box-shadow: 0 2px 0 var(--key-shadow);
}
.btn-chip.active {
  background: var(--text);
  color: var(--canvas);
  border-color: var(--text);
  box-shadow: 0 2px 0 var(--claret);
}
```
Under `prefers-reduced-motion: reduce`, disable transitions and `translateY` motion while keeping clear border/color active feedback.

---

## 4. App Shell & Navigation Architecture

### Routes
| Route | Screen | Notes |
| --- | --- | --- |
| `/` | Today (This Week) | Open pick, dynamic headline, live race + Wheel benchmark line, compact Wildcard |
| `/standings` | Standings | Weekly / Monthly / Overall + `vs the Wheel` ledger |
| `/portfolios` | Portfolios | Cole / Jon / Aditya / Shared + Rollover modal/sheet + Players Compared |
| `/history` | History | Weekly returns dot plot + archive (Desktop: master-detail with Week Detail right pane) |
| `/history/:weekId` | Week Detail | Direct URL still works on desktop & phone (on desktop highlights that week in split pane or opens detail cleanly) |
| `/wildcard` | Wildcard | Season Wildcard points, Regular points read-out, active rule/wager, past weeks |
| `/research` | Research Home / Split-Pane | Desktop: Watchlist + Search left, selected stock or Market/Calendar right |
| `/research/:ticker` | Stock Tearsheet | Desktop: Watchlist left + Stock right; Phone: Horizontal watchlist pills + full tearsheet |
| `/research/market` | Market | US market status + top headlines |
| `/research/calendar` | Calendar | Earnings / IPOs calendar |
| `/rules` | Rules | Broadsheet editorial reading layout |
| `/wheel` | **Redirect → `/`** | Retired UI page; keeps old links from 404ing while Wheel backend stays live |

### Desktop Layout (`>= 1024px`) — Top Newspaper Masthead
Replaces the v1 left sidebar completely:
1. **Edition Utility Bar (top slim strip, `--band`):** Left: `EDITION [Week #] · [Day, Date ET]` · Center/Right: scrolling `MarketStrip` (`SPY`, `QQQ`, `DIA`, `USO` + pulsing `● LIVE` or `As of …`) · Right: signed-in player name + `ThemeSwitch` (`System / Paper / Charcoal`) + `Rules` link.
2. **Main Masthead (`2px solid var(--rule-strong)` bottom border):**
   - Left: `Jongstocken` (`--font-display`) + Claret lock countdown tag (`LOCKS MON 4 PM · 2D 5H`).
   - Center/Right: Horizontal primary nav links (`Today`, `Standings`, `Portfolios`, `History`, `Wildcard`, `Research`) with `2px solid var(--claret)` active bottom rule.
   - Far Right: **`⌘K` Quick Jump button** (`Jump to ticker or page… [⌘K]`).
3. **Colophon Footer:** Quiet 1-line `--band` strip at the bottom of the page with `Rules`, timezone (`America/New_York`), and theme switch.

### Global `⌘K` Command Palette (Desktop & Tablet)
Triggered via `⌘K` / `Ctrl+K`, `/`, or clicking the masthead jump button:
- Live search across:
  1. Your watchlist tickers (instant, zero extra API calls)
  2. Ticker lookup (debounced `250ms`, reuses existing Research search / `/tickers/{symbol}` endpoint)
  3. Direct page jumps (`Today`, `Standings`, `Portfolios`, `History`, `Wildcard`, `Research`, `Market`, `Calendar`, `Rules`)
- Keyboard navigable (`↑`/`↓`, `Enter`, `Esc`).

### Phone Layout (`< 768px`) — 4-Tab Bottom Bar + Thumb Pick Sheet
1. **Compact Masthead Header:** Left: `Jongstocken` + lock countdown subline (`WEEK 03 · LOCKS 2D 5H`). Right: clean icon-only `Rules` button (`?` or book icon, `44px` target) + icon-only `ThemeSwitch` (`44px` target). **Zero text links jammed into the top bar.**
2. **Slim Market Tape:** Single-line scrolling index ribbon (`--band`) directly under the masthead.
3. **4-Tab Sticky Bottom Bar (`min-height: 56px`, `--surface`, top border `var(--rule-strong)`):**
   - **Today** (`/`) — active top rule `2px solid var(--claret)`
   - **Standings** (`/standings`, also stays active on `/portfolios` and `/history*`; renders a clean 3-button keycap sub-bar at the top of those screens: `Standings` | `Portfolios` | `History`)
   - **Research** (`/research*`; renders a clean 3-button keycap sub-bar: `Stocks` | `Market` | `Calendar`)
   - **Wildcard** (`/wildcard`)
4. **Thumb-Zone Pick & Wildcard Bottom Sheet:** On `Today`, tapping the compact "Your Week Pick & Wildcard Slip" bar slides a tactile bottom sheet straight into the thumb zone (ticker input with inline validation, 1-tap watchlist quick-pick chips, and 0–5 Wildcard wager keycaps) so weekly edits take one hand.

### Tablet Layout (`768px – 1023px`)
- Uses the **Top Newspaper Masthead** (compact horizontal tabs) + `⌘K` button, with single-column or 2-column broadsheet grids (split panes stack cleanly below `1024px`).

---

## 5. Screen-by-Screen Blueprint

### A. Today (`/`)
- **Dynamic Front-Page Headline:** Generated purely from existing `/weeks/running` + `/weeks/current` API data (no new backend endpoint):
  - Running week: e.g. *"Cole leads Week 3 by +3.24% on NVDA"* (or *"Week 3 is tied"* / *"Awaiting final prices"* / *"The first week opens soon"*).
- **Desktop Layout (12-col broadsheet with 1px vertical column rule):**
  - **Left 7 cols — Live Running Week:**
    - **Diverging Zero-Centered Race Chart (`LiveBars.tsx`):** Horizontal bars extending left (negative, `--loss`) or right (positive, `--gain`) of a strong `0%` vertical axis, sorted best first. A **vertical dashed line (`--wheel`)** labeled `Wheel +X.XX%` cuts across all three player rows so you immediately see who is ahead or behind the Wheel. Each row shows player color dot, name, ticker, `start → latest`, `Earnings` badge if applicable, `Ahead / Behind Wheel` tag, and right-aligned tabular return. Clicking any row opens `/research/:ticker`.
    - Quiet dashed benchmark row underneath: `— The Wheel · PLTR ($78.42) · +2.84%` (links to `/research/PLTR`, **not** `/wheel`).
  - **Right 5 cols — Action Column (Open Week):**
    - **Your Open Pick Panel (`--surface`, `1px solid var(--rule-strong)`):** Lock countdown, current pick (or focused ticker input if missing), inline ticker validation, `Change` / `Submit` primary Claret keycap, and **1-tap Watchlist Quick-Swap keycap chips** directly below.
    - **Next Week's Picks List:** Compact ruled rows showing each player's submitted pick or `Missing` badge + updated time.
    - **Wildcard Quick Panel:** Shown when a Wildcard rule is drawn — displays rule quote (`“Tickers starting with S”`), current entry, `0–5` Tactile Keycap wager selector, live stake text (`Win +3 if 1st · Lose −3 if last`), and `Season table →` link to `/wildcard`.
- **Phone Layout:**
  - Dynamic headline → 52px touch-friendly live race rows (with inline dashed Wheel benchmark row) → compact **"Your Week Slip · Tap to Edit"** summary panel that opens the Thumb-Zone Pick & Wildcard Bottom Sheet → Next Week's Picks list.

### B. Standings (`/standings`)
- **Desktop (8/4 ruled split):**
  - **Left 8 cols:** Keycap period selector (`Weekly` | `Monthly` | `Overall`) + metric selector (`Sum of %` | `Wins` | `Picks value`), ranked broadsheet table with `Leader` badge, tabular figures, and a dashed reference row at the bottom of `Sum of %` (`— The Wheel · for reference, not ranked`). Footer note linking to `/wildcard`.
  - **Right 4 cols — `vs the Wheel` Ledger:** Shows each player's `Beat–lost–tied` record, `% edge`, and warn badge `Losing to the Wheel` when `lost > beat`. **No button/link to `/wheel`.**
- **Phone:** Top sub-switcher (`Standings` | `Portfolios` | `History`) → compact metric keycaps → 52px ruled rows → `vs the Wheel` ledger below.

### C. Portfolios (`/portfolios`)
- **Desktop (8/4 ruled split):**
  - **Left 8 cols:** Player keycap switcher (`Cole (You)` | `Jon` | `Aditya` | `Shared`) → 3-column ruled Hero Ledger Strip (`Current Value` | `Dollars Put In` | `Total Return $ & %`) → Holdings table (ticker, `was OLD` rename note, week picked, return, value). Frozen positions on your own portfolio show a `FROZEN · CASH` warn badge and a Claret **Roll over** keycap that opens a crisp broadsheet Rollover Modal (no glass blur; solid `--surface` with `2px solid var(--rule-strong)`).
  - **Right 4 cols — Players Compared:** Horizontal comparison bars for Cole, Jon, Aditya, plus a quiet dashed reference line at the bottom showing The Wheel's `$1/spin` portfolio value (read-only benchmark, no `/wheel` link).
- **Phone:** Top sub-switcher (`Standings` | `Portfolios` | `History`) → scrollable player keycaps → Ledger summary → 50px holding rows → Rollover opens as a bottom sheet.

### D. History & Week Detail (`/history`, `/history/:weekId`)
- **Weekly Returns Dot Plot (`WeeklyDots.tsx`):** Clean SVG plot with shared `%` horizontal axis, solid `0%` vertical rule, ringed winner dot, and **The Wheel drawn as a short dashed vertical tick** (never a dot). Clicking any row selects that week.
- **Desktop (6/6 master-detail split):** Left 6 cols hold the Dot Plot + newest-first Weeks Archive (selected week marked with `--band` fill and `3px solid var(--claret)` left indicator). Right 6 cols render the selected **Week Detail** inline (final box score, start → end prices, split notes, `Winner` / `Missing` / `Void` badges, dashed Wheel row, and the week's Wildcard card). Direct URL `/history/:weekId` pre-selects that week.
- **Phone:** Top sub-switcher (`Standings` | `Portfolios` | `History`) → Dot Plot → 52px archive rows; tapping a week navigates to `/history/:weekId` with a Tactile Keycap `← Back to History` button.

### E. Wildcard (`/wildcard`)
- Now a **direct top-level tab** on both Desktop and Phone!
- **Desktop (7/5 ruled split):**
  - **Left 7 cols:** Two clearly separated editorial tables (never combined, per `WC-D16`):
    1. **Wildcard Points · Season** (ranked rows, signed `+`/`−` points in `--gain`/`--loss`, `Leader` badge, entries/wins/net wagered meta)
    2. **Regular Points · Season** (`+5 / +3 / +1`, explicit muted note: *"Tracked separately — never added to Wildcard points"*)
  - **Right 5 cols:** Active week's Wildcard rule card with inline ticker check, `0–5` Tactile Keycap wager selector, live stake text, and **Past Wildcard Weeks** archive below.
- **Phone:** Active rule & wager card on top → Wildcard Points table → Regular Points strip → Past weeks list.

### F. Research Wing (`/research`, `/research/:ticker`, `/research/market`, `/research/calendar`)
- **Desktop Master-Detail Split-Pane (3/9 or 4/8 split):**
  - **Left Pane:** Persistent `Find a stock` search input + **Your Watchlist (Live)** rows (with `ERN` badge and live quote flash) + Recently Viewed below. Clicking any stock updates the right pane immediately via `/research/:ticker`. Top sub-links switch to `Market` or `Calendar`.
  - **Right Pane (Stock Tearsheet):**
    - Editorial header: `ALLOWED` / `NOT ALLOWED` badge, exchange, market cap, P/E, `EARNINGS [Day]` claret badge, serif Company Name, live price + today's delta (flashes `--tick-up`/`--tick-down` for `700ms` on WebSocket trade), `★ Watching` secondary keycap, and **`Pick [TICKER]`** primary Claret keycap (lets you submit/swap your open week pick directly from Research, with confirmation toast!).
    - **Row 1 (2-col ruled panels):**
      1. **52-Week Price Range Gauge (`RangeBar`):** Visual track with exact Low, High, `% from high`, and an inverted-ink pin at the current price.
      2. **Wall St Consensus (`RecBars`):** Clean stacked Buy/Hold/Sell bar with total analyst count and exact numbers (`58 Buy · 4 Hold · 0 Sell`) + monthly trend.
    - **Row 2 (Tabbed Fundamental Charts):** Keycap switcher (`Quarterly EPS` | `Annual Revenue` | `Insider Sentiment`):
      1. **Quarterly EPS (`EpsBars`):** Paired vertical bars per quarter comparing **Estimate** (dashed outline, `--band`) vs **Actual** (solid `--gain` for beat / `--loss` for miss), with surprise `%` above each pair. Clicking/hovering a quarter updates the headline readout (`Q4 '26: Actual $0.89 vs Est $0.84 · BEAT +6.0%`).
      2. **Annual Revenue (`ColumnBars`):** Labeled fiscal year columns with dollar totals printed cleanly and YoY `%` growth above.
      3. **Insider Sentiment:** Zero-centered vertical MSPR bars (`−100` to `+100`, `--gain` buying above zero, `--loss` selling below zero).
    - **Row 3:** News this week, Similar companies (keycap chips linking straight into Research), Latest insider trades, SEC filings (`Show all` keycap toggle on long lists).
- **Phone Layout:** Sub-bar (`Stocks` | `Market` | `Calendar`) → horizontal scrollable watchlist quick-chips at the top of Stock pages → stacked single-column tearsheet with sticky/easy-reach `Watch` + `Pick` keycap buttons.

### G. Rules (`/rules`)
- Styled like a crisp broadsheet feature article: `68ch` max width, `--font-display` serif headings, `--font-ui` body copy (`15px`, `1.65` line-height), ruled tables with tabular figures. Update `frontend/content/rules.md` only if needed to note that The Wheel runs silently as a benchmark without a separate Wheel page.

---

## 6. Micro-Interactions, States & Accessibility

- **Live Tick Flash:** Whenever a Finnhub WebSocket trade updates a price on `Research`, `Watchlist`, or `MarketStrip`, apply a `700ms` CSS keyframe fade from `--tick-up` (uptick) or `--tick-down` (downtick) back to transparent. Zero layout shift (`tabular-nums`).
- **Tactile Press Feedback:** All keycap buttons compress `2px` downward over `80ms` on `:active`.
- **Loading / Empty / Error States:** Preserve every existing state contract from [DESIGN.md](DESIGN.md) (`Skeleton`, `ErrorNote` with Retry keycap, `Empty`, `Out of date` stale badge, `Toast`, Cloudflare Access session-expired reload banner). Replace shimmer gradients with a subtle warm `--band` pulse that fits newsprint.
- **Accessibility:**
  - All light & dark text tokens maintain WCAG AA (`>= 4.5:1` for text, `>= 3:1` for graphical bars/dots).
  - Keyboard focus: crisp `2px solid var(--claret)` outline with `2px` offset on every interactive element.
  - Phone touch targets: `>= 44px` on buttons/tabs, `>= 48–52px` on list rows.
  - `prefers-reduced-motion: reduce`: disables tick flashes, keycap translation, bottom-sheet slides, and ticker marquee scroll.

---

## 7. Phased Build Plan

Follow [RULES.md](RULES.md): **one phase at a time**, each on its own git branch off `main`, with passing `npm run build` + `npm test`, a `context/CHANGELOG.md` entry, and step-by-step manual test instructions at **375px** (phone) and **1280px** (desktop). Stop and wait for Cole's confirmation after each phase.

| Phase | Scope | Key Files Touched | Done When |
| --- | --- | --- | --- |
| **RD1** | **Design System Foundation:** Install Fraunces, Source Sans 3, IBM Plex Mono (remove Inter); rewrite `tokens.css` (FT Salmon Paper + Warm Charcoal Dark); update `index.html` `theme-color`; build Tactile Keycap buttons, ruled panels, badges, and updated `components/ui/index.tsx` primitives. | `frontend/package.json`, `frontend/index.html`, `frontend/src/styles/tokens.css`, `frontend/src/styles/app.css`, `frontend/src/components/ui/index.tsx` | `npm run build` & `npm test` pass; light & dark tokens render with zero contrast issues; keycap hover/active states verified at 375px & 1280px. |
| **RD2** | **App Shell, Masthead, `⌘K`, 4-Tab Phone Nav & Hide Wheel UI:** Replace desktop left sidebar with Top Newspaper Masthead; build `CommandPalette.tsx` (`⌘K`); implement 4-tab phone bottom bar (`Today · Standings · Research · Wildcard`) + sub-bars; remove Wheel nav link, `Wheel.tsx`, `SlotMachine.tsx`, `RouletteWheel.tsx`, `lib/slot.ts`, and redirect `/wheel` → `/`. | `frontend/src/App.tsx`, `frontend/src/components/MarketStrip.tsx`, `frontend/src/components/CommandPalette.tsx` (new), remove `Wheel.tsx`/`SlotMachine.tsx`/`RouletteWheel.tsx`/`lib/slot.ts` | All routes resolve cleanly at 375px, 768px, 1280px; `/wheel` redirects to `/`; `⌘K` opens, filters, and jumps via keyboard; zero top-bar link overflow on phone; tests updated & passing. |
| **RD3** | **Today Screen, Diverging Race Chart & Phone Pick Sheet:** Rebuild `ThisWeek.tsx` as broadsheet front page with dynamic headline; upgrade `LiveBars.tsx` to zero-centered diverging bars with vertical dashed Wheel reference line; add 1-tap watchlist swap chips; build `PickSheet.tsx` thumb-zone bottom sheet for phone pick + Wildcard editing. | `frontend/src/screens/ThisWeek.tsx`, `frontend/src/components/charts/LiveBars.tsx`, `frontend/src/components/PickSheet.tsx` (new), `frontend/src/components/WheelParts.tsx` | Pick submit/change, locked/missing/error states, watchlist quick-swap, Wildcard wager `0–5`, and phone bottom sheet all pass tests & manual checks. |
| **RD4** | **Standings, Portfolios & Master-Detail History:** Restyle `Standings.tsx` (8/4 broadsheet + `vs the Wheel` without `/wheel` link); restyle `Portfolios.tsx` (3-col ledger strip, broadsheet Rollover modal/sheet, read-only Wheel reference line); upgrade `History.tsx` + `WeekDetail.tsx` + `WeeklyDots.tsx` into Desktop master-detail split-pane and Phone drill-down. | `frontend/src/screens/Standings.tsx`, `frontend/src/screens/Portfolios.tsx`, `frontend/src/screens/History.tsx`, `frontend/src/screens/WeekDetail.tsx`, `frontend/src/components/charts/WeeklyDots.tsx` | All Standings metrics/periods, Rollover flow end-to-end, dot plot with dashed Wheel tick, and master-detail week selection pass tests & manual checks. |
| **RD5** | **Wildcard & Rules Broadsheet Pass:** Restyle `Wildcard.tsx` and `WildcardParts.tsx` (7/5 broadsheet split, keycap `0–5` wagers, strictly separate Wildcard vs Regular points tables); restyle `Rules.tsx` as editorial reading column and update `frontend/content/rules.md` to reflect the silent Wheel benchmark. | `frontend/src/screens/Wildcard.tsx`, `frontend/src/components/WildcardParts.tsx`, `frontend/src/screens/Rules.tsx`, `frontend/content/rules.md` | Wildcard page renders cleanly from top-level tab on phone & desktop; Regular & Wildcard points remain separate; tests pass. |
| **RD6** | **Research Split-Pane, Upgraded Finnhub Charts & Final QA:** Convert desktop Research into master-detail split-pane (live Watchlist left, Stock Tearsheet right) with 1-click "Pick for Next Week" CTA; upgrade `ResearchCharts.tsx` (52W RangeBar pin, paired Actual-vs-Estimate clickable `EpsBars`, Revenue `ColumnBars` with YoY, zero-centered Insider MSPR bars, `RecBars`); add 700ms live tick flash; restyle `Market.tsx` & `Calendar.tsx`; update `context/DESIGN.md` & `context/README.md` to point to v2. | `frontend/src/screens/research/*`, `frontend/src/components/charts/ResearchCharts.tsx`, `context/DESIGN.md`, `context/README.md` | All Research screens & charts work with mocked fixtures + live Finnhub; `npm run build`, `npm test`, and backend `pytest` all green; full manual walkthrough at 375px & 1280px approved by Cole. |

---

## 8. How to Start in a New Conversation

In a fresh session on this repo, paste:

> Read `context/README.md`, `context/RULES.md`, and `context/REDESIGN_PLAN.md`. Create a branch for phase `RD1` and implement `RD1` only — run `npm run build` and `npm test`, add a `context/CHANGELOG.md` entry, and give me manual test steps at 375px and 1280px before starting `RD2`.
