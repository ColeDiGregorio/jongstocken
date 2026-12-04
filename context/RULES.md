# RULES

Owned by Cole + Claude. Every AI session and every contributor follows these. If a rule here conflicts with anything else in the repo, this file wins; if it conflicts with context/PLAN.md, ask Cole.

## How work gets done

1. **Build from the plan.** context/PLAN.md is the build spec. Build phase by phase, in order. Every decision in it is settled.
2. **One phase at a time.** A phase is done only when:
   - its "Done when" test passes,
   - context/CHANGELOG.md has an entry,
   - the AI has given step-by-step manual test instructions.

   Then stop and wait for Cole to confirm before starting the next phase.
3. **Update phase status** in context/PLAN.md at the end of each phase.
4. **Don't change settled things on your own.** No changes to a decided game rule, the data model or the tech stack without Cole. If the spec is ambiguous, ask instead of guessing.
5. **Never call the live Tiingo API from tests.** Use the fake provider and recorded responses.
6. **Never commit secrets.** Real values live only in `.env` (git-ignored). `.env.example` holds fake values only.

## When something unexpected comes up

If you hit a problem the plan didn't foresee (a data quirk, a library limit, a rule that doesn't cover a case, a design that won't hold), **stop before working around it.**

1. Scan the whole project: context/PLAN.md, the rest of context/, the code and the tests.
2. Weigh the options against the full scope: game rules, scoring, data model, later phases and the planned frontend — not just the file in front of you.
3. Present the best solution to Cole, with the other options and their trade-offs, and wait for his go-ahead.
4. Once he decides, record it in the "Decisions made during the build" table in context/PLAN.md and in context/CHANGELOG.md.

## Rules of the road for contributors

- **Core is Cole's.** `backend/app/domain/`, `backend/app/db/models*`, `backend/migrations/` and `backend/app/config.py` need Cole's review to change.
- **A new feature** = its own branch, its own router in `api/`, its own service, its own tests.
- **Every change** adds a context/CHANGELOG.md entry naming the parts it touched.
- **Every step ends** with the AI's step-by-step manual test instructions; the branch owner runs them before pushing.
- **Never push to `main`.** Push your own branch and open a pull request (CONTRIBUTING.md). Only Cole updates the server.
- **Merging:** Cole merges into main once tests pass. No formal approval gate beyond that.

## Technical rules that are easy to get wrong

- **Money is Decimal.** Prices NUMERIC(14,4), returns NUMERIC(12,8). API values go string → Decimal, never through float.
- **Time:** store timestamptz in UTC; show America/New_York. Trading days come only from exchange_calendars (XNYS) — never hand-code holidays.
- **Raw prices + split factors.** Never use Tiingo's adjusted prices (they fold in dividends).
- **domain/ is pure.** No database, network, clock or env access in `backend/app/domain/`. Pass "now" in as an argument.
- **Results are derived.** Portfolios and standings are computed from stored facts, never stored by hand. Jobs are idempotent.
- **Swappable rules** (tie handling, missed-pick penalty) each live in one small function with its own tests.
- **Identity** comes from the `Cf-Access-Authenticated-User-Email` header in prod (`DEV_USER_EMAIL` in dev). Never expose the api port outside 127.0.0.1.
- **Errors** are JSON with a short `code` and `message` (e.g. `pick_locked`, `ticker_not_allowed`, `ticker_taken`, `unknown_player`).
