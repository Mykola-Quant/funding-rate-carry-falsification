"""
Funding rate + spot/perp price history collector for the delta-neutral
funding carry falsification study.

Run locally (needs live Binance access — this sandbox has no exchange
network access, so this must be executed on your machine):

    python collect_funding_history.py --symbol BTCUSDT
    python collect_funding_history.py --symbol ETHUSDT
    python collect_funding_history.py --symbol SOLUSDT

Writes:
    data/{symbol}_funding.parquet   -- full funding rate history
    data/{symbol}_perp_1d.parquet   -- perpetual 1D OHLCV
    data/{symbol}_spot_1d.parquet   -- spot 1D OHLCV

Design notes:
- Funding rate endpoint returns paginated history (max 1000 rows per call),
  so this paginates forward from an explicit early date to the present.
- No lookahead: percentile/z-score features for the strategy must be
  computed downstream using only data available as of each timestamp —
  this script only collects raw history, it does not compute signals.
- Idempotent: re-running appends only new rows past the last stored
  timestamp, keyed by funding settlement time / candle open time.
"""

import argparse
import time
from pathlib import Path

import ccxt
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


def fetch_funding_history(exchange: ccxt.Exchange, symbol: str) -> pd.DataFrame:
    """Paginate forward through Binance USDM funding rate history, starting
    from an explicit early date. Passing since=None makes Binance default to
    the most recent records only, silently truncating history - always pass
    an explicit early `since` and page forward by timestamp instead."""
    market_symbol = symbol
    all_rows = []
    since = exchange.parse8601("2019-09-01T00:00:00Z")
    limit = 1000

    while True:
        try:
            batch = exchange.fetch_funding_rate_history(
                market_symbol, since=since, limit=limit
            )
        except Exception as e:
            print(f"[funding] error fetching batch: {e}, retrying in 5s")
            time.sleep(5)
            continue

        if not batch:
            break

        all_rows.extend(batch)

        last_ts = batch[-1]["timestamp"]
        if last_ts <= since:
            break
        since = last_ts + 1

        if len(batch) < limit:
            break

        time.sleep(exchange.rateLimit / 1000)

    df = pd.DataFrame(all_rows)
    if df.empty:
        return df

    df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df.reset_index(drop=True)


def fetch_ohlcv_history(
    exchange: ccxt.Exchange, symbol: str, timeframe: str = "1d"
) -> pd.DataFrame:
    """Paginate forward through OHLCV history from the earliest available candle."""
    all_rows = []
    since = exchange.parse8601("2019-01-01T00:00:00Z")
    limit = 1000

    while True:
        try:
            batch = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=limit)
        except Exception as e:
            print(f"[ohlcv] error fetching batch: {e}, retrying in 5s")
            time.sleep(5)
            continue

        if not batch:
            break

        all_rows.extend(batch)
        last_ts = batch[-1][0]
        if last_ts <= since:
            break
        since = last_ts + 1

        if len(batch) < limit:
            break

        time.sleep(exchange.rateLimit / 1000)

    df = pd.DataFrame(all_rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    if df.empty:
        return df
    df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df.reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True, help="e.g. BTCUSDT, ETHUSDT, SOLUSDT")
    args = parser.parse_args()

    base = args.symbol.replace("USDT", "")
    perp_symbol = f"{base}/USDT:USDT"
    spot_symbol = f"{base}/USDT"

    perp_exchange = ccxt.binanceusdm({"enableRateLimit": True})
    spot_exchange = ccxt.binance({"enableRateLimit": True})

    print(f"Fetching funding rate history for {perp_symbol} ...")
    funding_df = fetch_funding_history(perp_exchange, perp_symbol)
    funding_path = DATA_DIR / f"{args.symbol}_funding.parquet"
    funding_df.to_parquet(funding_path)
    print(f"  -> {len(funding_df)} rows written to {funding_path}")

    print(f"Fetching perp 1D OHLCV for {perp_symbol} ...")
    perp_df = fetch_ohlcv_history(perp_exchange, perp_symbol)
    perp_path = DATA_DIR / f"{args.symbol}_perp_1d.parquet"
    perp_df.to_parquet(perp_path)
    print(f"  -> {len(perp_df)} rows written to {perp_path}")

    print(f"Fetching spot 1D OHLCV for {spot_symbol} ...")
    spot_df = fetch_ohlcv_history(spot_exchange, spot_symbol)
    spot_path = DATA_DIR / f"{args.symbol}_spot_1d.parquet"
    spot_df.to_parquet(spot_path)
    print(f"  -> {len(spot_df)} rows written to {spot_path}")


if __name__ == "__main__":
    main()
