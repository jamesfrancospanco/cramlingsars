"""
Historical price data helpers.
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame


def get_daily_bars(data_client, symbol: str, history_days: int) -> pd.DataFrame:
    """Fetch daily bars for a single symbol as a clean, single-index DataFrame."""
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=datetime.now(timezone.utc) - timedelta(days=history_days),
        adjustment="split",  # Without this, Alpaca returns raw/unadjusted prices, so a
                              # real stock split looks like an overnight crash in the
                              # moving averages this feeds -- could fire a fake death_cross
                              # sell or suppress a real golden_cross buy for weeks.
    )
    bar_set = data_client.get_stock_bars(request)
    df = bar_set.df

    if df is None or df.empty:
        return pd.DataFrame()

    # alpaca-py returns a MultiIndex (symbol, timestamp) even for one symbol.
    if isinstance(df.index, pd.MultiIndex):
        df = df.xs(symbol, level=0)

    df = df.sort_index()
    return df
