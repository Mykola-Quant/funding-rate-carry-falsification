"""
Delta-neutral funding rate carry — analysis script.

Implements the methodology locked in PREREGISTRATION.md:
- V1: static percentile threshold entry
- V2: rolling z-score threshold entry
- V3: hedge rebalancing frequency comparison (no-rebalance vs rebalance-at-settlement)
- V4: cross-asset generalization (BTC/ETH/SOL run independently)

Statistical procedure (Section 7):
- Chronological split-half OOS using the locked split date in data/SPLIT_DATE.txt
- Permutation test: shuffle entry timing, preserving trade count and holding length
- Bootstrap CI (10,000 resamples) on mean net return
- Bonferroni correction across 4 variants x 3 assets = 12 tests

No lookahead: all percentile/z-score thresholds are computed using only
trailing data available as of each timestamp.

Run:
    python scripts/run_analysis.py
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

# --- Cost model (Section 5, locked) ---
PERP_TAKER_FEE = 0.0004       # 0.04% per side
SPOT_TAKER_FEE = 0.0010       # 0.10% per side
SLIPPAGE_PER_LEG = 0.0005     # 5bps per leg per execution
REBALANCE_DRIFT_THRESHOLD = 0.01  # 1% notional drift triggers rebalance

# --- Strategy parameters (Section 4, locked) ---
TRAILING_WINDOW_DAYS = 90
PERCENTILE_THRESHOLD = 0.90
ZSCORE_THRESHOLD = 1.5
HOLD_PERIODS = 3  # 3 funding settlements = 24h

N_BOOTSTRAP = 10_000
N_PERMUTATIONS = 2_000
N_TESTS_FOR_BONFERRONI = 12  # 4 variants x 3 assets
ALPHA_ADJUSTED = 0.10 / N_TESTS_FOR_BONFERRONI
ALPHA_PRIMARY = 0.10  # unadjusted, for the headline V1/BTCUSDT test only


def load_split_date() -> pd.Timestamp:
    split_path = DATA_DIR / "SPLIT_DATE.txt"
    raw = split_path.read_text().strip()
    return pd.Timestamp(raw)


def load_funding(symbol: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA_DIR / f"{symbol}_funding.parquet")
    df = df.sort_values("datetime").reset_index(drop=True)
    if "fundingRate" not in df.columns:
        if "info" in df.columns:
            df["fundingRate"] = df["info"].apply(
                lambda x: float(x.get("fundingRate", np.nan)) if isinstance(x, dict) else np.nan
            )
        else:
            raise ValueError(f"Cannot find funding rate column for {symbol}")
    df["fundingRate"] = pd.to_numeric(df["fundingRate"], errors="coerce")
    return df[["datetime", "fundingRate"]].dropna()


def load_ohlcv(symbol: str, kind: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA_DIR / f"{symbol}_{kind}_1d.parquet")
    return df.sort_values("datetime").reset_index(drop=True)


def compute_rolling_features(funding: pd.DataFrame) -> pd.DataFrame:
    """Compute trailing percentile rank and z-score of |funding rate|,
    using only data available up to (not including) each row's own timestamp
    to avoid lookahead. 90-day trailing window at ~3 settlements/day = ~270
    prior observations."""
    df = funding.copy()
    window = TRAILING_WINDOW_DAYS * 3

    abs_rate = df["fundingRate"].abs()

    trailing = abs_rate.shift(1).rolling(window=window, min_periods=window // 2)

    df["trailing_mean"] = trailing.mean()
    df["trailing_std"] = trailing.std()
    df["zscore"] = (abs_rate - df["trailing_mean"]) / df["trailing_std"]

    # percentile of each value within its own strictly-prior trailing window
    pct_ranks = []
    values = abs_rate.values
    for i in range(len(values)):
        lo = max(0, i - window)
        hist = values[lo:i]  # strictly prior values, no lookahead
        if len(hist) < window // 2:
            pct_ranks.append(np.nan)
        else:
            pct_ranks.append((hist < values[i]).mean())
    df["pct_rank"] = pct_ranks

    return df


def get_price_at_or_after(ohlcv: pd.DataFrame, ts: pd.Timestamp) -> float:
    idx = ohlcv["datetime"].searchsorted(ts)
    if idx >= len(ohlcv):
        return np.nan
    return ohlcv.iloc[idx]["close"]


def simulate_variant(
    funding: pd.DataFrame,
    perp: pd.DataFrame,
    spot: pd.DataFrame,
    trigger_col: str,
    trigger_threshold: float,
    rebalance: bool,
) -> pd.DataFrame:
    """Simulate the delta-neutral carry strategy for one variant."""
    trades = []
    i = 0
    n = len(funding)

    while i < n - HOLD_PERIODS:
        row = funding.iloc[i]
        trigger_val = row[trigger_col]

        if pd.isna(trigger_val) or trigger_val <= trigger_threshold:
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
        basis_drift = abs(perp_price_pnl + spot_price_pnl)

        entry_cost = PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG
        exit_cost = PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG

        rebalance_cost = 0.0
        if rebalance and basis_drift > REBALANCE_DRIFT_THRESHOLD:
            rebalance_cost = PERP_TAKER_FEE + SLIPPAGE_PER_LEG

        net_return = (
            funding_pnl
            + perp_price_pnl
            + spot_price_pnl
            - entry_cost
            - exit_cost
            - rebalance_cost
        )

        trades.append(
            {
                "entry_ts": entry_ts,
                "exit_ts": exit_ts,
                "direction": direction,
                "funding_pnl": funding_pnl,
                "basis_drift": basis_drift,
                "net_return": net_return,
            }
        )

        i += HOLD_PERIODS

    return pd.DataFrame(trades)


def permutation_test(funding: pd.DataFrame, perp: pd.DataFrame, spot: pd.DataFrame,
                      observed_trades: pd.DataFrame, trigger_col: str,
                      n_perm: int = N_PERMUTATIONS) -> dict:
    """Build a null distribution by randomizing entry timing."""
    if observed_trades.empty:
        return {"p_value": np.nan, "null_mean": np.nan, "null_std": np.nan}

    n_trades = len(observed_trades)
    n_funding = len(funding)
    rng = np.random.default_rng(42)

    null_means = []
    for _ in range(n_perm):
        starts = rng.integers(0, n_funding - HOLD_PERIODS, size=n_trades)
        rets = []
        for s in starts:
            entry_ts = funding.iloc[s]["datetime"]
            exit_row = funding.iloc[s + HOLD_PERIODS]
            exit_ts = exit_row["datetime"]

            entry_perp = get_price_at_or_after(perp, entry_ts)
            entry_spot = get_price_at_or_after(spot, entry_ts)
            exit_perp = get_price_at_or_after(perp, exit_ts)
            exit_spot = get_price_at_or_after(spot, exit_ts)
            if any(np.isnan(x) for x in [entry_perp, entry_spot, exit_perp, exit_spot]):
                continue

            funding_sign = np.sign(funding.iloc[s]["fundingRate"])
            if funding_sign == 0:
                continue
            direction = -funding_sign

            funding_pnl = sum(
                -direction * funding.iloc[s + h]["fundingRate"] for h in range(HOLD_PERIODS)
            )
            perp_pnl = -direction * (exit_perp - entry_perp) / entry_perp
            spot_pnl = direction * (exit_spot - entry_spot) / entry_spot
            cost = 2 * (PERP_TAKER_FEE + SPOT_TAKER_FEE + 2 * SLIPPAGE_PER_LEG)
            rets.append(funding_pnl + perp_pnl + spot_pnl - cost)

        if rets:
            null_means.append(np.mean(rets))

    null_means = np.array(null_means)
    observed_mean = observed_trades["net_return"].mean()
    p_value = (null_means >= observed_mean).mean()

    return {
        "p_value": float(p_value),
        "null_mean": float(null_means.mean()),
        "null_std": float(null_means.std()),
        "observed_mean": float(observed_mean),
    }


def bootstrap_ci(returns: pd.Series, n_boot: int = N_BOOTSTRAP) -> dict:
    if len(returns) == 0:
        return {"mean": np.nan, "ci_low": np.nan, "ci_high": np.nan}
    rng = np.random.default_rng(123)
    arr = returns.values
    boot_means = np.array([
        rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(n_boot)
    ])
    return {
        "mean": float(arr.mean()),
        "ci_low": float(np.percentile(boot_means, 2.5)),
        "ci_high": float(np.percentile(boot_means, 97.5)),
    }


def run_variant_for_symbol(symbol: str, variant: str, split_date: pd.Timestamp) -> dict:
    funding = load_funding(symbol)
    perp = load_ohlcv(symbol, "perp")
    spot = load_ohlcv(symbol, "spot")

    funding = compute_rolling_features(funding)

    if variant == "V1":
        trigger_col, threshold, rebalance = "pct_rank", PERCENTILE_THRESHOLD, False
    elif variant == "V2":
        trigger_col, threshold, rebalance = "zscore", ZSCORE_THRESHOLD, False
    elif variant == "V3_no_rebalance":
        trigger_col, threshold, rebalance = "pct_rank", PERCENTILE_THRESHOLD, False
    elif variant == "V3_rebalance":
        trigger_col, threshold, rebalance = "pct_rank", PERCENTILE_THRESHOLD, True
    else:
        raise ValueError(f"Unknown variant {variant}")

    trades = simulate_variant(funding, perp, spot, trigger_col, threshold, rebalance)

    if trades.empty:
        return {"symbol": symbol, "variant": variant, "n_trades": 0}

    is_trades = trades[trades["entry_ts"] < split_date]
    oos_trades = trades[trades["entry_ts"] >= split_date]

    result = {
        "symbol": symbol,
        "variant": variant,
        "n_trades": len(trades),
        "n_is": len(is_trades),
        "n_oos": len(oos_trades),
    }

    for label, subset in [("is", is_trades), ("oos", oos_trades)]:
        if len(subset) == 0:
            result[f"{label}_mean_return"] = np.nan
            result[f"{label}_p_value"] = np.nan
            continue
        boot = bootstrap_ci(subset["net_return"])
        result[f"{label}_mean_return"] = boot["mean"]
        result[f"{label}_ci_low"] = boot["ci_low"]
        result[f"{label}_ci_high"] = boot["ci_high"]

        perm = permutation_test(funding, perp, spot, subset, trigger_col)
        result[f"{label}_perm_p_value"] = perm["p_value"]
        result[f"{label}_perm_null_mean"] = perm["null_mean"]

    return result


def main():
    split_date = load_split_date()
    print(f"Using locked split date: {split_date}")

    all_results = []
    variants = ["V1", "V2", "V3_no_rebalance", "V3_rebalance"]

    for symbol in SYMBOLS:
        for variant in variants:
            print(f"Running {variant} on {symbol} ...")
            res = run_variant_for_symbol(symbol, variant, split_date)
            all_results.append(res)
            print(f"  -> {res}")

    results_df = pd.DataFrame(all_results)
    out_path = RESULTS_DIR / "variant_results.csv"
    results_df.to_csv(out_path, index=False)
    print(f"\nAll results written to {out_path}")

    with open(RESULTS_DIR / "run_metadata.json", "w") as f:
        json.dump(
            {
                "split_date": str(split_date),
                "alpha_primary_unadjusted": ALPHA_PRIMARY,
                "alpha_bonferroni_adjusted": ALPHA_ADJUSTED,
                "n_tests_for_bonferroni": N_TESTS_FOR_BONFERRONI,
                "n_bootstrap": N_BOOTSTRAP,
                "n_permutations": N_PERMUTATIONS,
            },
            f,
            indent=2,
        )


if __name__ == "__main__":
    main()
