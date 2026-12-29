# Kalshi fixtures

Responses of Kalshi's public endpoints (`GET /markets/{ticker}`,
`GET /historical/markets/{ticker}`, `GET /milestones?related_event_ticker=...`). Each file is
`{"status_code": ..., "json": ...}`, like tests/fixtures/finnhub.

- `real_*.json`: saved from Kalshi as they came, apart from that wrapper.
- The others are tonight's made-up games for the end-to-end tests, in the same shape
  (fields, types and nesting copied from the real ones): their tickers aren't real markets.
