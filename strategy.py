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
    long_term_ma_window: int = None,
    dip_lookback_days: int = None,
    dip_threshold_pct: float = None,
) -> dict:
    """
    Returns a dict with:
      - golden_cross: short MA just crossed above long MA (normal buy signal)
      - death_cross: short MA just crossed below long MA (exit signal)
      - breakout: close is above its prior N-day high
      - volume_spike: today's volume is well above its recent average
      - high_conviction: golden_cross AND breakout AND volume_spike together
      - dip_eligible: a GUARDED dip-buy signal -- down at least
        dip_threshold_pct from its own recent dip_lookback_days high, but
        ONLY while still above its long_term_ma_window-day average. Stays
        False (and is never computed) unless all three of
        long_term_ma_window/dip_lookback_days/dip_threshold_pct are passed in.
      - pullback_pct: how far below that recent high today's close is
        (negative number, or None if not computed/not enough history) --
        used to rank which ticker is "most red" when more than one qualifies
      - ok: whether there was enough history to compute the core signals
    """
    min_rows_needed = max(long_window, breakout_lookback, long_term_ma_window or 0) + 2
    not_enough_history = {
        "golden_cross": False,
        "death_cross": False,
        "breakout": False,
        "volume_spike": False,
        "high_conviction": False,
        "dip_eligible": False,
        "pullback_pct": None,
        "ok": False,
    }
    if df.empty or len(df) < min_rows_needed:
        return not_enough_history

    d = df.copy()
    d["ma_short"] = d["close"].rolling(short_window).mean()
    d["ma_long"] = d["close"].rolling(long_window).mean()
    # prior high excludes today's own bar, so "breakout" means a genuinely new high
    d["prior_high"] = d["close"].rolling(breakout_lookback).max().shift(1)
    # Matches backtest.py's compute_vectorized_signals(): the average excludes
    # today's own volume (shift(1) first) so a huge spike can't inflate the
    # baseline it's being compared against, and uses short_window (not a
    # separate hardcoded 30) so this always matches whatever's been backtested.
    d["avg_volume"] = d["volume"].shift(1).rolling(short_window).mean()

    latest = d.iloc[-1]
    prev = d.iloc[-2]

    if pd.isna(prev["ma_short"]) or pd.isna(prev["ma_long"]) or pd.isna(latest["ma_short"]) or pd.isna(latest["ma_long"]):
        return not_enough_history

    golden_cross = bool(prev["ma_short"] <= prev["ma_long"] and latest["ma_short"] > latest["ma_long"])
    death_cross = bool(prev["ma_short"] >= prev["ma_long"] and latest["ma_short"] < latest["ma_long"])
    breakout = bool(not pd.isna(latest["prior_high"]) and latest["close"] > latest["prior_high"])
    volume_spike = bool(not pd.isna(latest["avg_volume"]) and latest["volume"] > volume_mult * latest["avg_volume"])

    high_conviction = golden_cross and breakout and volume_spike

    dip_eligible = False
    pullback_pct = None
    dip_buy_requested = (
        long_term_ma_window is not None
        and dip_lookback_days is not None
        and dip_threshold_pct is not None
    )
    if dip_buy_requested:
        d["long_term_ma"] = d["close"].rolling(long_term_ma_window).mean()
        # recent high excludes today's own bar, same as prior_high above
        d["recent_high"] = d["close"].rolling(dip_lookback_days).max().shift(1)
        latest = d.iloc[-1]  # re-fetch now that the two new columns exist
        if not pd.isna(latest["long_term_ma"]) and not pd.isna(latest["recent_high"]) and latest["recent_high"] > 0:
            pullback_pct = (latest["close"] / latest["recent_high"]) - 1.0
            still_in_uptrend = latest["close"] > latest["long_term_ma"]
            dip_eligible = bool(still_in_uptrend and pullback_pct <= -dip_threshold_pct)

    return {
        "golden_cross": golden_cross,
        "death_cross": death_cross,
        "breakout": breakout,
        "volume_spike": volume_spike,
        "high_conviction": high_conviction,
        "dip_eligible": dip_eligible,
        "pullback_pct": pullback_pct,
        "ok": True,
    }
