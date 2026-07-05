# Delta-Neutral Funding Rate Carry — Falsification Study

Part of a public portfolio of pre-registered falsification studies on
retail-accessible crypto trading signals. See prior work:
`friday-monday-fade-falsification`, `volatility-breakout-falsification`,
`turtle-soup-smt-falsification`, `retail-crypto-alpha`.

**Status: Falsified.** Full methodology locked in `PREREGISTRATION.md`
before any data was collected. Split date locked before any result was
computed (`data/SPLIT_DATE.txt`, `2023-02-06`).

## Result

The base hypothesis — that a delta-neutral position (long spot / short
perp, or the inverse) initiated when funding rate exceeds a trailing
percentile threshold produces a net-of-cost positive return — is
**falsified** across all three pre-registered assets (BTC, ETH, SOL) and
all pre-registered variants (V1 static percentile, V2 rolling z-score, V3
rebalanced/non-rebalanced).

Out-of-sample mean net return per trade is negative in every single
symbol x variant combination tested, with no exceptions:

| Symbol  | Variant | OOS mean net return | OOS trades |
|---------|---------|---------------------|------------|
| BTCUSDT | V1      | -0.428%             | 119        |
| BTCUSDT | V2      | -0.433%             | 150        |
| ETHUSDT | V1      | -0.425%             | 131        |
| ETHUSDT | V2      | -0.428%             | 139        |
| SOLUSDT | V1      | -0.417%             | 189        |
| SOLUSDT | V2      | -0.396%             | 128        |

Decision rule from Section 8 of the pre-registration (positive net return
required after full cost model, on both chronological halves) is not met
for any test. Rebalancing frequency (V3) made no measurable difference —
see below for why.

## Why it fails: two distinct mechanisms, not one

Breaking `net_return` into components (`scripts/diagnose_components.py`,
full output in `results/component_breakdown.csv`) shows the failure mode is
**not the same for every asset** — this is the more useful finding than
the topline falsification alone.

**BTC and ETH: a cost-floor problem.** Round-trip trading costs (perp +
spot taker fees + slippage on both legs) are a flat 0.48% per trade. Mean
funding income per trade never exceeds ~0.22% even in the best in-sample
period. The signal never gets close to clearing costs — the same pattern
found in `retail-crypto-alpha`: whatever funding-timing edge exists is
far smaller than the cost floor, full stop.

**SOL in-sample: a basis-risk problem, not a cost problem.** For SOL V2 in
the in-sample period, mean funding income per trade was 0.55% — *above*
the 0.48% cost floor. The strategy still lost money, because the residual
price PnL (the two legs failing to offset each other, i.e. basis drift)
averaged -0.23% per trade, erasing the funding edge. This is a materially
different failure mode: enough raw carry existed, but wasn't safely
collectible net of basis risk.

**Rebalancing essentially never triggered.** The pre-registered 1% basis
drift threshold for triggering a rebalance was crossed in 0-2.7% of
trades across all symbol/variant combinations. The rebalancing mechanism
as specified is inactive in practice and is not what explains the
failure — basis drift is a real cost, but it's a passive one (via price
divergence at exit), not one large enough to trip the rebalance trigger.

**IS -> OOS funding income compression.** Mean funding PnL per trade drops
substantially from the in-sample period (2019-2023) to out-of-sample
(2023-2026) across every symbol. Whatever funding volatility briefly made
SOL's in-sample carry viable did not persist, consistent with maturing
market-maker/arbitrage capital compressing funding-rate extremes over
time — the same direction of effect (retail-accessible edges decaying)
found throughout this portfolio, just via a different mechanism (capital
flow into funding arbitrage) than the technical-pattern arbitrage argued
for prior studies.

## What this does and doesn't rule out

- This falsifies the *specific* pre-registered specification: 90-day
  trailing percentile/z-score threshold, 3-settlement (24h) hold, taker
  fees, 5bps slippage, non-overlapping trades, on BTC/ETH/SOL perpetuals
  vs spot on Binance.
- It does not test maker-fee execution, other hold lengths, other
  trailing windows, or genuinely dynamic (intra-hold) rebalancing rather
  than a threshold-triggered one. Those are reasonable follow-ups but are
  new pre-registrations, not adjustments to this one.
- The basis-risk finding for SOL suggests that *if* a viable version of
  this trade exists, the open problem is basis-risk control (tighter
  hedge ratio maintenance), not funding-timing sophistication — a useful
  redirection for anyone pursuing this further.

## Structure

- `PREREGISTRATION.md` — locked hypotheses, thresholds, cost model, decision
  rule, written before any data was collected.
- `scripts/collect_funding_history.py` — funding rate + spot/perp OHLCV
  collector (Binance USDM via ccxt).
- `scripts/run_analysis.py` — signal construction (no lookahead), cost
  model, permutation test, bootstrap CI, IS/OOS split per the locked
  methodology.
- `scripts/diagnose_components.py` — post-hoc decomposition of net_return
  into funding PnL / basis drift / trading costs, to explain *why* the
  headline result holds, not just confirm that it does.
- `data/` — raw collected history and the locked split date.
- `results/` — `variant_results.csv` (headline test results),
  `component_breakdown.csv` (diagnostic decomposition), `run_metadata.json`.

## License

MIT
