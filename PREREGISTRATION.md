# Pre-Registration: Delta-Neutral Funding Rate Carry Falsification

**Date registered:** 2026-07-05
**Author:** Mykola-Quant
**Status:** Locked prior to data collection. No hypothesis, threshold, or variant may be added or altered after results are observed.

## 1. Motivation

Prior falsification work in this portfolio (`friday-monday-fade-falsification`,
`volatility-breakout-falsification`, `turtle-soup-smt-falsification`,
`retail-crypto-alpha`) has consistently falsified publicly-described retail
technical patterns (candlestick setups, ICT/SMC constructs, volatility
breakouts, order-flow momentum) once realistic transaction costs are applied.

The working thesis going into this study: structural mechanisms that require
capital efficiency, hedging infrastructure, or balance-sheet cost to exploit
(market making, funding carry, systematic macro) are less picked-over by
retail arbitrage than chart patterns, and may show a different survival rate
under the same falsification methodology. This study is the first direct test
of that thesis. A null result here (structural edge also dies) is treated as
equally publishable and equally interesting as a positive result.

## 2. Base Hypothesis (H0 to falsify)

**H_base:** A delta-neutral position (long spot, short perpetual futures, or
the inverse) initiated when the perpetual funding rate exceeds a
pre-registered threshold produces a mean net-of-cost return over the
subsequent holding period that is statistically indistinguishable from zero.

**H_alt:** The above strategy produces a mean net-of-cost return
significantly greater than zero (one-sided).

Rejecting H_base (i.e., finding H_alt supported) on **both chronological
halves simultaneously** at p < 0.10 is required to claim any signal. Default
assumption remains **no edge** until that bar is cleared.

## 3. Universe and Data

- **Instruments:** BTCUSDT, ETHUSDT, SOLUSDT perpetual futures on Binance USDM,
  paired with corresponding spot pairs (BTCUSDT, ETHUSDT, SOLUSDT spot).
- **Funding rate history:** 8-hour funding periods, full available history per
  symbol from Binance funding rate API (`fapi/v1/fundingRate`).
- **Price data:** 1D OHLCV for both spot and perpetual, plus funding-period
  aligned price snapshots for entry/exit timing precision.
- **Period:** Full available Binance funding history through data collection
  date. Split chronologically in half (first half = in-sample / development,
  second half = out-of-sample), consistent with prior studies. Exact split
  date to be recorded in `data/SPLIT_DATE.txt` before any result is computed.

## 4. Entry / Exit Rule (Base Specification)

- **Entry trigger:** Funding rate at a given 8h settlement exceeds the
  **90th percentile** of that symbol's trailing 90-day funding rate
  distribution (percentile computed only on data available up to that point —
  no lookahead).
- **Direction:** If funding is positive (longs pay shorts), go short
  perpetual / long spot. If funding is unusually negative (shorts pay
  longs), go long perpetual / short spot. Threshold applies symmetrically
  (90th percentile of |funding rate|, direction follows sign).
- **Holding period:** Fixed at 3 funding periods (24h) from entry, closed at
  the next 1D close after the third funding settlement. This is arbitrary in
  the same sense the 10-day barrier was arbitrary in prior studies — flagged
  as a parameter to be varied in pre-registered variants (Section 6), not
  re-tuned after seeing results.
- **Position sizing:** Fixed notional, delta-neutral by construction (spot
  and perp legs sized to offset at entry). No pyramiding, no scaling.

## 5. Cost Model (locked before results are computed)

- Perpetual futures taker fee: 0.04% per side (Binance USDM standard tier).
- Spot taker fee: 0.10% per side.
- Funding paid/received: modeled explicitly per settlement using actual
  historical funding rate, not assumed constant.
- Hedge rebalancing: since spot and perp move together but not identically
  (basis drift), rebalancing cost is modeled at each funding settlement if
  drift exceeds 1% of notional — this is the primary candidate mechanism for
  eating the carry and must not be omitted or approximated as zero.
- Slippage: 5bps per leg per execution as a conservative baseline (to be
  compared against `retail-crypto-alpha` cost-floor findings for consistency).

## 6. Pre-Registered Variants

All four to be run and reported regardless of outcome, same as prior studies:

1. **V1 — Static threshold:** As specified in Section 4 (90th percentile,
   trailing 90-day window).
2. **V2 — Rolling z-score trigger:** Entry when funding rate z-score
   (trailing 90-day mean/std) exceeds 1.5, instead of percentile rank. Tests
   sensitivity to threshold construction.
3. **V3 — Hedge rebalancing frequency:** Compare no-rebalance (static hedge
   held to exit) vs rebalance-at-each-funding-settlement. Tests whether
   rebalancing cost is what kills the edge.
4. **V4 — Cross-asset generalization:** Same rule (V1 spec) applied
   independently to ETHUSDT and SOLUSDT, not just BTCUSDT. An edge that only
   appears on one asset is treated as a regime artifact, consistent with the
   XAU-vs-dollar finding in `turtle-soup-smt-falsification`.

## 7. Statistical Procedure

- Chronological split-half OOS (first half / second half), consistent with
  prior repos in this portfolio.
- Permutation test: shuffle entry timing against the realized funding-rate
  and price series (preserving trade count and holding-period length) to
  build a null distribution, per the entry-time permutation logic under
  discussion elsewhere. Report percentile of realized result in null.
- Bootstrap confidence intervals (10,000 resamples) on mean net return.
- Bonferroni correction across the 4 variants × 3 assets tested (12 tests),
  adjusted alpha = 0.10 / 12 ≈ 0.0083 for any variant-level claim; the
  headline base-hypothesis test (V1, BTCUSDT only) is evaluated at the
  unadjusted p < 0.10 threshold on both halves as the primary decision rule.

## 8. Decision Rule

Signal is only claimed live if:
(a) p < 0.10 on **both** chronological halves independently for the primary
test (V1, BTCUSDT), **and**
(b) the result survives the permutation-null comparison, **and**
(c) net return remains positive after the full cost model including hedge
rebalancing.

Failing any of (a)-(c) is reported as falsification, consistent with the
"default = no edge" stance applied throughout this portfolio.

## 9. What Would Change This Registration

Nothing, once data collection begins. Any deviation required by data
availability (e.g., insufficient history on SOLUSDT) will be documented in
`results/DEVIATIONS.md` with a timestamp before any hypothesis test is run,
not after.
