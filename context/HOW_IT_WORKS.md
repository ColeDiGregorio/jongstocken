# How jongstocken works (for builders)

A short tour for Jon and Aditya. Read this once, then use it as a map.

How to set up your computer and send changes to Cole: [CONTRIBUTING.md](../CONTRIBUTING.md).

---

## 1. The game in 30 seconds

- Each week, everyone picks **one US stock**. No two people can pick the same one.
- Picks **lock Monday at 4 PM ET**. The week runs **Tuesday open → Monday close**.
- Best % change wins the week. A missed pick counts as the week's worst return.
- Every pick also puts **$1** into that stock, held forever. That's your portfolio.
- **The Wheel** draws a random stock each week after the lock as a silent benchmark (never wins or ranks; shows inline as a dashed reference).
- **The Wildcard** is an optional weekly side game (a random rule, a stock that fits it, and a 0–5 point wager) tracked on its own `/wildcard` page without touching Standings.
- **Kalshi** (`/kalshi`) shows Jon's paper bets on NBA games, sent by his trader before each tipoff, with results from Kalshi. Paper only, never part of the game. Plan: [KALSHI_PLAN.md](KALSHI_PLAN.md).

The full rules are on the site's Rules page and in [PLAN.md](PLAN.md).

---

## 2. The big picture

```
 Your phone / laptop
        │
        ▼
 Cloudflare  ── checks you're one of the players (email code)
        │
        ▼
 Cole's server (Docker)
   ┌────────────────────────────────────────────┐
   │  api     the website + the API             │
   │  worker  timed jobs (lock, prices, results)│
   │  db      Postgres: all the saved data      │
   └────────────────────────────────────────────┘
        │
        ▼
 Tiingo   ── where the game's stock prices come from
 Finnhub  ── company facts, news and live prices for the Research tabs only
 Kalshi   ── NBA market results and game start times for the Kalshi page only
```

- **api** does two things: it shows the website, and it answers `/api/v1/...` requests from the website.
- **worker** runs on a clock. It locks the week on Monday, fetches prices every evening, and scores the week when it ends.
- **db** stores facts only: players, weeks, picks, prices. Standings and portfolios are **calculated** from those facts every time. They're never typed in by hand.

- **Kalshi** is another separate part. Jon's trader sends each night's paper bets to one upload address (its own Cloudflare token, nothing else), and the worker's hourly `settle_kalshi` job reads results and start times from Kalshi's public data. Nothing in the game reads it.

- **Research** (Stocks, Market, Calendar) is a separate part of the site for looking stocks up before you pick. It reads Finnhub and never changes the game: scores and portfolios only ever use Tiingo's prices. Plan and rules: [RESEARCH_PLAN.md](RESEARCH_PLAN.md).

Your local copy is the same three containers on your computer, with **fake prices**. Research works locally only if your `.env` has your own `FINNHUB_API_KEY` (free at finnhub.io); without it those tabs say they're off.

---

## 3. Folder map

Only the parts you'll touch:

```
backend/app/
  api/        URLs. One file per feature. Reads the request, calls a service, returns JSON.
  services/   The actual work: "submit a pick", "build the standings".
  domain/     Pure game math: calendar, scoring, rankings.        ← Cole's (ask first)
  db/         Tables and database helpers.                        ← models are Cole's
  jobs/       The worker's schedule.
  providers/  Talking to Tiingo (and the fake price source) and Finnhub (Research).
backend/tests/  Tests. unit/ = fast, no database. integration/ = real database.
backend/migrations/  Database changes.                            ← Cole's (ask first)

frontend/src/
  screens/     One file per page (ThisWeek, Standings, Portfolios, History, Wildcard, Kalshi, Rules);
               research/ holds the Research pages (ResearchHome, Stock, Market, Calendar).
  components/  Shared building blocks: ui/ (cards, rows, badges), charts/.
  api/         How the website calls the backend: types.ts, hooks.ts, client.ts.
  lib/         Formatting (%, $, dates) and player colors.
  styles/      tokens.css (colors, sizes) and app.css.
  App.tsx      The page list and the navigation bar.
```

---

## 4. How one click travels (example: submitting a pick)

1. You type `NVDA` and press **Submit** → `frontend/src/screens/ThisWeek.tsx`
2. The website sends `PUT /api/v1/weeks/1/picks/2` → `frontend/src/api/client.ts`
3. The api checks who you are, then hands off → `backend/app/api/picks.py`
4. The service checks the rules: is it before the lock, is the stock allowed, has nobody else taken it? Then it saves the pick → `backend/app/services/picks.py`
5. If a rule fails, the service raises an error with a short code (for example `ticker_taken`). The website turns that code into a friendly message → `frontend/src/lib/format.ts`

Every feature follows this path: **screen → api file → service → database.**

---

## 5. Where does my change go?

| I want to… | Change these |
| --- | --- |
| Change how a page looks | `frontend/src/screens/<Page>.tsx`, maybe `styles/app.css` |
| Add a new page | New file in `screens/`, add it to `App.tsx` (routes + `NAV`) |
| Show new data on a page | Backend: api file + service + test. Frontend: type in `api/types.ts`, hook in `api/hooks.ts`, use it in the screen |
| Add a new backend URL | New file in `backend/app/api/`, add it to the list in `backend/app/main.py` |
| Add a new calculation (stats, streaks…) | New file in `backend/app/services/` + tests |
| Change a game rule or scoring | **Ask Cole first.** That's `domain/` |
| Add a database column or table | **Ask Cole first.** That's `db/models.py` + a migration |
| Add a new timed job | `backend/app/jobs/` + a service. Ask Cole: it runs on his server |
| Add something to Research | Backend: `services/research.py` + `api/research.py` + a test on a recorded Finnhub response (`tests/fixtures/finnhub/`). Frontend: `api/research.ts` and `screens/research/`. The game must never read Finnhub |

---

## 6. Recipe: a new feature from start to finish

Say you want a **"My stats"** card: how many picks you've made and how many weeks you've won.

Tell Claude what you want and it writes the code. This is the shape it should take, so you can tell if it's on track.

**1. Service: the work** (`backend/app/services/stats.py`)
```python
def my_stats(session, player) -> MyStats:
    ...  # read picks and week results, count them
```

**2. API file: the URL** (`backend/app/api/stats.py`)
```python
router = APIRouter(tags=["stats"])

@router.get("/stats/me")
def stats_me(session: SessionDep, player: PlayerDep) -> MyStatsOut:
    return MyStatsOut.of(my_stats(session, player))
```
Then add `stats` to the list in `backend/app/main.py`. That line also makes sure only signed-in players can reach it.

**3. Test it** (`backend/tests/integration/test_stats_api.py`)
Make a week and a few picks in a test database, call `/api/v1/stats/me`, and check the numbers. Copy the setup from `test_running_week_api.py`.

**4. Frontend: get the data**
- `api/types.ts`: describe the shape (`MyStats`).
- `api/hooks.ts`: `export const useMyStats = () => useQuery({ queryKey: ["stats", "me"], queryFn: () => api<MyStats>("/stats/me") });`

**5. Frontend: show it** (in a screen)
```tsx
const stats = useMyStats();
if (stats.isPending) return <Card label="My stats"><SkeletonRows /></Card>;
if (stats.isError) return <Card label="My stats"><ErrorNote error={stats.error} retry={() => stats.refetch()} /></Card>;
if (stats.data.picks === 0) return <Card label="My stats"><Empty>No picks yet.</Empty></Card>;
return <Card label="My stats">…</Card>;
```
Always handle all four: **loading, error, empty, data.** When there's no data, say so in plain words. Never show $0.00 or a blank card.

**6. Add a changelog entry** in [CHANGELOG.md](CHANGELOG.md). Then test, try it locally, and send it to Cole ([CONTRIBUTING.md](../CONTRIBUTING.md), step 3).

---

## 7. The rules that matter most

1. **Money is never a float.** Prices and % values are `Decimal` in Python and strings in JSON. The website formats them with `lib/format.ts`.
2. **Never hard-code dates or holidays.** Market days come from the NYSE calendar in `domain/calendar.py`.
3. **Pass "now" in.** Use `NowDep` in api files and a `now` argument in services. Tests can then pretend it's any time.
4. **Errors are a short code + a message**, e.g. `{"code": "ticker_taken", "message": "…"}`. Raise `NotFoundError`, `ConflictError` and the like from `services/errors.py`.
5. **Calculate, don't store.** Standings and portfolios are worked out from picks and prices.
6. **No real Tiingo calls in tests.** Use the fake provider.
7. **No secrets in Git.** Real keys and emails live only in `.env`.
8. **Use the existing building blocks.** Use `Card`, `Row`, `Badge`, `Empty` and `Return` from `components/ui`, and the colors in `styles/tokens.css`. Design details: [DESIGN.md](DESIGN.md).
9. **Ask Cole before touching** `domain/`, `db/models.py`, `migrations/` or `config.py`, or before changing a game rule.

---

## 8. Checking your work

Ask Claude: *"Run every test and check."* It runs these:

```bash
cd backend
uv run pytest                 # backend tests
uv run ruff check .           # code style
uv run ruff format --check .  # formatting

cd ../frontend
npm install
npm run build                 # type check + build
npm test                      # frontend tests
```

Database tests (in `tests/integration/`) skip on your computer unless you set them up (see [README.md](README.md)). GitHub runs them on every pull request, so check those results before you text Cole.

Then try it for real:

```bash
docker compose up -d --build     # from the jongstocken folder
```

Open http://127.0.0.1:8000. To play as someone else locally, change `DEV_USER_EMAIL` in `.env` and run that command again.

Handy pages:
- http://127.0.0.1:8000/docs lets you try every API URL by hand.
- `docker compose logs -f api` shows what the backend is doing.

---

## 9. Words you'll see

| Word | Meaning |
| --- | --- |
| **week** | Tue–Mon game week. Status goes open → locked → final (or void if nobody picked) |
| **lock** | The moment picks freeze (Monday 4 PM ET, earlier on half days) |
| **finalize** | The worker scoring a finished week, Monday evening |
| **position** | One pick's $1, held forever |
| **frozen / cash** | A stock stopped trading; its money sits as cash until its owner rolls it over |
| **rollover** | Moving that cash into a new stock |
| **shared portfolio** | $3 per pick (one from each player), in every stock anyone picked |
| **Access** | Cloudflare's login in front of the site |
| **Tiingo** | The stock price service (the only one the game uses) |
| **Finnhub** | The data service behind Research (free key, about 50 calls a minute) |
| **Research** | The Stocks, Market and Calendar tabs: look-up only, never part of scoring |
| **watchlist** | Your own list of stocks on Research (others don't see it) |
| **the Wheel** | Weekly random-stock benchmark shown inline; never wins or ranks |
| **the Wildcard** | Optional weekly side game (random restriction + 0–5 pt wager) on `/wildcard` |
| **Kalshi** | Jon's paper NBA bets on `/kalshi`; shares the Wildcard tab on phones; never part of the game |
| **paper bet** | A bet the model would have made at the price on offer; no real money moves |
| **fake provider** | Made-up prices for local testing |

More detail when you need it:
- [ARCHITECTURE.md](ARCHITECTURE.md): every part, in depth
- [RULES.md](RULES.md): the full rules
- [PLAN.md](PLAN.md): the game rules and past decisions
