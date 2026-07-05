"""
Cost/PnL component breakdown for the funding rate carry trades.

Decomposes net_return into:
- funding_pnl        : income/expense from collecting the funding rate itself
- price_pnl          : perp_price_pnl + spot_price_pnl (should be small if
                        truly delta-neutral; basis_drift is its magnitude)
- trading_costs      : entry_cost + exit_cost (+ rebalance_cost if applicable)

This answers the question the raw net_return numbers don't: is the strategy
failing because funding income is too small, because basis risk (price legs
not actually offsetting) is large, or because round-trip trading costs alone
exceed whatever funding is collected?

Run:
    python scripts/diagnose_components.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_analysis import (  # noqa: E402
    SYMBOLS,
    PERP_TAKER_FEE,
    SPOT_TAKER_FEE,
    SLIPPAGE_PER_LEG,
    REBALANCE_DRIFT_THRESHOLD,
    PERCENTILE_THRESHOLD,
    ZSCORE_THRESHOLD,
    load_split_date,
    load_funding,
    load_ohlcv,
    compute_rolling_features,
    get_price_at_or_after,
    HOLD_PERIODS,
)

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


def simulate_with_components(funding, perp, spot, trigger_col, threshold, rebalance):
    """Same simulation as run_analysis.simulate_variant, but records each
    cost/PnL component separately instead of only the collapsed net_return."""
    rows = []
    i = 0
    n = len(funding)
    entry_cost_flat = PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG
    exit_cost_flat = PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG

    while i < n - HOLD_PERIODS:
        row = funding.iloc[i]
        trigger_val = row[trigger_col]

        if pd.isna(trigger_val) or trigger_val <= threshold:
            i += 1
            continue

        entry_ts = row["datetime"]
        funding_sign = np.sign(row["fundingRate"])
        if funding_sign == 0:
            i += 1
            continue

        entry_perp_price = get_price_at_or_after(perp, entry_ts)
        entry_spot_price = get_price_at_or_after(spot, entry_ts)
        if np.isnan(entry_perp_price) or np.isnan(entry_spot_price):
            i += 1
            continue

        direction = -funding_sign

        funding_pnl = 0.0
        for h in range(HOLD_PERIODS):
            settle_row = funding.iloc[i + h]
            funding_pnl += -direction * settle_row["fundingRate"]

        exit_row = funding.iloc[i + HOLD_PERIODS]
        exit_ts = exit_row["datetime"]
        exit_perp_price = get_price_at_or_after(perp, exit_ts)
        exit_spot_price = get_price_at_or_after(spot, exit_ts)
        if np.isnan(exit_perp_price) or np.isnan(exit_spot_price):
            i += 1
            continue

        perp_price_pnl = -direction * (exit_perp_price - entry_perp_price) / entry_perp_price
        spot_price_pnl = direction * (exit_spot_price - entry_spot_price) / entry_spot_price
        basis_drift_signed = perp_price_pnl + spot_price_pnl

        rebalance_cost = 0.0
        if rebalance and abs(basis_drift_signed) > REBALANCE_DRIFT_THRESHOLD:
            rebalance_cost = PERP_TAKER_FEE + SLIPPAGE_PER_LEG

        trading_costs = entry_cost_flat + exit_cost_flat + rebalance_cost

        rows.append(
            {
                "entry_ts": entry_ts,
                "funding_pnl": funding_pnl,
                "price_pnl": basis_drift_signed,
                "trading_costs": trading_costs,
                "net_return": funding_pnl + basis_drift_signed - trading_costs,
            }
        )

        i += HOLD_PERIODS

    return pd.DataFrame(rows)


def main():
    split_date = load_split_date()
    variants = {
        "V1": ("pct_rank", PERCENTILE_THRESHOLD, False),
        "V2": ("zscore", ZSCORE_THRESHOLD, False),
        "V3_no_rebalance": ("pct_rank", PERCENTILE_THRESHOLD, False),
        "V3_rebalance": ("pct_rank", PERCENTILE_THRESHOLD, True),
    }

    summary_rows = []

    for symbol in SYMBOLS:
        funding = compute_rolling_features(load_funding(symbol))
        perp = load_ohlcv(symbol, "perp")
        spot = load_ohlcv(symbol, "spot")

        for variant_name, (trigger_col, threshold, rebalance) in variants.items():
            trades = simulate_with_components(funding, perp, spot, trigger_col, threshold, rebalance)
            if trades.empty:
                continue

            for label, subset in [
                ("full", trades),
                ("is", trades[trades["entry_ts"] < split_date]),
                ("oos", trades[trades["entry_ts"] >= split_date]),
            ]:
                if len(subset) == 0:
                    continue
                summary_rows.append(
                    {
                        "symbol": symbol,
                        "variant": variant_name,
                        "period": label,
                        "n_trades": len(subset),
                        "mean_funding_pnl": subset["funding_pnl"].mean(),
                        "mean_price_pnl": subset["price_pnl"].mean(),
                        "mean_abs_price_pnl": subset["price_pnl"].abs().mean(),
                        "mean_trading_costs": subset["trading_costs"].mean(),
                        "mean_net_return": subset["net_return"].mean(),
                        "pct_trades_rebalanced": (
                            (subset["trading_costs"] > (2 * (PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG))).mean()
                            if rebalance else np.nan
                        ),
                    }
                )

    summary_df = pd.DataFrame(summary_rows)
    out_path = RESULTS_DIR / "component_breakdown.csv"
    summary_df.to_csv(out_path, index=False)

    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", None)
    print(summary_df.to_string(index=False))
    print(f"\nWritten to {out_path}")


if __name__ == "__main__":
    main()
