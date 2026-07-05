# Delta-Neutral Funding Rate Carry — Falsification Study

Part of a public portfolio of pre-registered falsification studies on
retail-accessible crypto trading signals. See prior work:
`friday-monday-fade-falsification`, `volatility-breakout-falsification`,
`turtle-soup-smt-falsification`, `retail-crypto-alpha`.

**Status:** Pre-registered, data collection not yet started.

## What this tests

Unlike prior studies in this portfolio (which falsified publicly-described
technical/chart patterns), this study tests a structural mechanism: whether
a delta-neutral position that collects perpetual futures funding rate,
initiated when funding is unusually high, produces a net-of-cost positive
return. See `PREREGISTRATION.md` for the full locked methodology, cost
model, pre-registered variants, and decision rule — none of which may change
after results are observed.

## Why this one might be different

Prior studies in this portfolio have consistently falsified retail technical
patterns after realistic transaction costs. The working thesis here is that
structural mechanisms requiring hedging infrastructure and balance-sheet
cost (funding carry, market making, systematic macro) may be less arbitraged
away by retail flow than chart patterns. This is the first direct test of
that thesis in this portfolio — a null result (structural edge also dies)
is reported with the same rigor and is considered an equally useful outcome
as a positive one.

## Structure

- `PREREGISTRATION.md` — locked hypotheses, thresholds, cost model, decision
  rule. Written before any data was collected.
- `scripts/collect_funding_history.py` — funding rate + spot/perp OHLCV
  collector (Binance USDM via ccxt). Must be run with live exchange access.
- `data/` — raw collected history (not committed until collection is
  complete and the split date is locked).
- `results/` — analysis outputs, written only after the methodology in
  `PREREGISTRATION.md` is fully executed.

## License

MIT
