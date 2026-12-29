# Kalshi fixtures

Responses of Kalshi's public market endpoints (`GET /markets/{ticker}` and
`GET /historical/markets/{ticker}`), in the shape Kalshi documents and the fields seen on a
real KXNBAGAME market (`status`, `result`, `settlement_value_dollars`, `settlement_ts`,
dollar amounts as strings). They were written by hand for K2, because the build environment
couldn't reach Kalshi; the tickers are made up. K4 checks them against one real finalized
market and one archived market from the server, and replaces them if anything differs.

Each file is `{"status_code": ..., "json": ...}`, like tests/fixtures/finnhub.
