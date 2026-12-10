"""
Signal logic: moving-average crossover, breakout, and volume-spike detection.

This is a plain trend-following rule set, not a predictive model. It does not
guarantee profit; it reacts to price action that has already happened.
"""
import pandas as pd


def compute_signals(
    df: pd.DataFrame,
    short_window: int,
    long_window: int,
    breakout_lookback: int,
    volume_mult: float,
) -> dict:
    """
    Returns a dict with:
      - golden_cross: short MA just crossed above long MA (normal buy signal)
      - death_cross: short MA just crossed below long MA (exit signal)
      - breakout: close is above its prior N-day high
      - volume_spike: today's volume is well above its recent average
      - high_conviction: golden_cross AND breakout AND volume_spike together
      - ok: whether there was enough history to compute all of this
    """
    min_rows_needed = max(long_window, breakout_lookback) + 2
    if df.empty or len(df) < min_rows_needed:
        return {
            "golden_cross": False,
            "death_cross": False,
            "breakout": False,
            "volume_spike": False,
            "high_conviction": False,
            "ok": False,
        }

    d = df.copy()
    d["ma_short"] = d["close"].rolling(short_window).mean()
    d["ma_long"] = d["close"].rolling(long_window).mean()
    # prior high excludes today's own bar, so "breakout" means a genuinely new high
    d["prior_high"] = d["close"].rolling(breakout_lookback).max().shift(1)
    d["avg_volume"] = d["volume"].rolling(30).mean()

    latest = d.iloc[-1]
    prev = d.iloc[-2]

    if pd.isna(prev["ma_short"]) or pd.isna(prev["ma_long"]) or pd.isna(latest["ma_short"]) or pd.isna(latest["ma_long"]):
        return {
            "golden_cross": False,
            "death_cross": False,
            "breakout": False,
            "volume_spike": False,
            "high_conviction": False,
            "ok": False,
        }

    golden_cross = bool(prev["ma_short"] <= prev["ma_long"] and latest["ma_short"] > latest["ma_long"])
    death_cross = bool(prev["ma_short"] >= prev["ma_long"] and latest["ma_short"] < latest["ma_long"])
    breakout = bool(not pd.isna(latest["prior_high"]) and latest["close"] > latest["prior_high"])
    volume_spike = bool(not pd.isna(latest["avg_volume"]) and latest["volume"] > volume_mult * latest["avg_volume"])

    high_conviction = golden_cross and breakout and volume_spike

    return {
        "golden_cross": golden_cross,
        "death_cross": death_cross,
        "breakout": breakout,
        "volume_spike": volume_spike,
        "high_conviction": high_conviction,
        "ok": True,
    }
