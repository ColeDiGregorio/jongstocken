# Dos and don'ts

## Do

- Read context/RULES.md and the current phase in context/PLAN.md before writing code.
- Use `Decimal` for every price, return and dollar amount.
- Get trading days and lock times from exchange_calendars (XNYS).
- Keep `domain/` pure and pass "now" in as an argument.
- Use the fake price provider and recorded responses in tests.
- Freeze time in tests with time-machine; fake HTTP with respx.
- Make every job safe to run twice.
- Add a CHANGELOG.md entry naming the parts you touched.
- End each step with manual test instructions.
- Stop and ask Cole when the plan doesn't cover a case.

## Don't

- Don't call the live Tiingo API from tests.
- Don't commit `.env`, API keys or passwords.
- Don't use `float` for money, or Tiingo's adjusted prices.
- Don't hard-code holidays, half days or "Monday".
- Don't store portfolios or standings by hand; compute them.
- Don't change game rules, the data model or the tech stack without Cole.
- Don't edit core (`domain/`, `db/models`, `migrations/`, `config.py`) without Cole's review.
- Don't expose the api or db ports beyond 127.0.0.1.
- Don't start the next phase before Cole confirms the current one.
