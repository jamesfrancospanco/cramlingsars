"""
Single-pass entrypoint for GitHub Actions.

Each run does ONE check and exits (no infinite loop) -- GitHub's own
scheduler is what calls this repeatedly, on the cadence set in the
workflow YAML files.

Usage:
  python run.py stop_loss   -- checks every open position's stop-loss/take-profit, exits
  python run.py daily       -- recomputes signals for every ticker, buys/sells, exits

Privacy note (only matters on a PUBLIC repo): the console output of every
step is visible to anyone, since that's what a public repo's Actions log
shows. So specific tickers/dollar amounts are logged at DEBUG level, which
is below the console's INFO threshold and therefore never printed -- only
the terse summary counts (INFO level) show up publicly. The real detail
always still exists in your own Alpaca account history regardless.
"""
import sys
import logging

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest

import config
from data import get_daily_bars
from risk import position_size_dollars
from strategy import compute_signals

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("trading_bot")

trading_client = TradingClient(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY, paper=config.PAPER_TRADING)
data_client = StockHistoricalDataClient(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY)


def get_account_snapshot():
    account = trading_client.get_account()
    # Deliberately .cash, not .buying_power -- see config.py note. Never uses margin/leverage.
    return float(account.cash), float(account.equity)


def get_open_positions():
    return {p.symbol: p for p in trading_client.get_all_positions()}


def sell_all(symbol: str, reason: str):
    positions = get_open_positions()
    pos = positions.get(symbol)
    if not pos:
        return
    try:
        order = MarketOrderRequest(
            symbol=symbol,
            qty=pos.qty,
            side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
        )
        trading_client.submit_order(order)
        log.debug(f"SELL {symbol}: qty={pos.qty} reason={reason}")  # detail -- not public
    except Exception:
        log.exception(f"Failed to sell a position (reason={reason})")


def buy_dollars(symbol: str, dollar_amount: float, reason: str):
    if dollar_amount < config.MIN_TRADE_DOLLARS:
        log.debug(f"Skipping buy: below minimum trade size")
        return
    try:
        order = MarketOrderRequest(
            symbol=symbol,
            notional=round(dollar_amount, 2),
            side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY,
        )
        trading_client.submit_order(order)
        log.debug(f"BUY {symbol}: ${dollar_amount:.2f} reason={reason}")  # detail -- not public
    except Exception:
        log.exception(f"Failed to buy a position (reason={reason})")


def run_stop_loss_check():
    positions = get_open_positions()
    checked = 0
    triggered = 0
    for symbol, pos in positions.items():
        checked += 1
        try:
            avg_entry = float(pos.avg_entry_price)
            current_price = float(pos.current_price)
            if avg_entry <= 0:
                continue
            pct_change = (current_price - avg_entry) / avg_entry

            if pct_change <= -config.STOP_LOSS_PCT:
                sell_all(symbol, reason="stop_loss")
                triggered += 1
            elif config.TAKE_PROFIT_PCT and pct_change >= config.TAKE_PROFIT_PCT:
                sell_all(symbol, reason="take_profit")
                triggered += 1
        except Exception:
            log.exception("Error checking stop-loss for a position")

    log.info(f"Stop-loss check complete: {checked} position(s) checked, {triggered} exit(s) triggered")


def run_daily_check():
    cash, portfolio_value = get_account_snapshot()
    positions = get_open_positions()
    checked = 0
    buys = 0
    sells = 0
    trend_bought_this_run = False
    dip_candidates = []  # (pullback_pct, symbol) -- most negative = most "red"

    for symbol in config.TICKERS:
        checked += 1
        try:
            df = get_daily_bars(data_client, symbol, config.HISTORY_DAYS)
            signals = compute_signals(
                df,
                config.SHORT_MA_WINDOW,
                config.LONG_MA_WINDOW,
                config.BREAKOUT_LOOKBACK_DAYS,
                config.VOLUME_SPIKE_MULTIPLIER,
                config.LONG_TERM_MA_WINDOW,
                config.DIP_LOOKBACK_DAYS,
                config.DIP_THRESHOLD_PCT,
            )

            if not signals["ok"]:
                continue

            holds_position = symbol in positions

            if holds_position and signals["death_cross"]:
                sell_all(symbol, reason="trend_reversal")
                sells += 1
                continue

            if not holds_position and (signals["golden_cross"] or signals["breakout"] or signals["high_conviction"]):
                override_pct = config.TICKER_POSITION_OVERRIDES.get(symbol)
                if override_pct is not None:
                    # This ticker is on a tighter leash: never the all-cash
                    # high-conviction sizing, always capped at its own pct,
                    # whatever combination of signals fired.
                    size = position_size_dollars(
                        cash,
                        portfolio_value,
                        False,
                        override_pct,
                        config.CASH_FLOOR_PCT,
                    )
                else:
                    size = position_size_dollars(
                        cash,
                        portfolio_value,
                        signals["high_conviction"],
                        config.NORMAL_POSITION_PCT,
                        config.CASH_FLOOR_PCT,
                    )
                if signals["high_conviction"]:
                    reason = "high_conviction"
                elif signals["golden_cross"]:
                    reason = "golden_cross"
                else:
                    reason = "breakout"
                buy_dollars(symbol, size, reason=reason)
                buys += 1
                cash = max(0.0, cash - size)
                trend_bought_this_run = True
                continue

            # Not holding, no trend-based trigger today -- might still
            # qualify for the dip-buy fallback below, checked only after
            # every ticker's trend signals have had their turn.
            if not holds_position and config.DIP_BUY_ENABLED and signals["dip_eligible"]:
                dip_candidates.append((signals["pullback_pct"], symbol))

        except Exception:
            log.exception("Error processing signals for a ticker")

    # Dip-buy fallback: only runs if NOTHING trend-based bought anywhere
    # this run, and only buys the single most-beaten-down eligible ticker --
    # same rule proven out in stress_test_slowbleed.py and
    # stress_test_historicalmix.py before this went live.
    if not trend_bought_this_run and dip_candidates and cash >= config.MIN_TRADE_DOLLARS:
        dip_candidates.sort()
        _, symbol = dip_candidates[0]
        # Dip-buys are never high-conviction sizing anyway, but an
        # overridden ticker still uses its own tighter pct cap here too
        # (instead of falling back to the normal 12%).
        size = position_size_dollars(
            cash,
            portfolio_value,
            False,
            config.TICKER_POSITION_OVERRIDES.get(symbol, config.NORMAL_POSITION_PCT),
            config.CASH_FLOOR_PCT,
        )
        buy_dollars(symbol, size, reason="dip_buy")
        buys += 1
        cash = max(0.0, cash - size)

    log.info(f"Daily signal check complete: {checked} ticker(s) checked, {buys} buy(s), {sells} sell(s)")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("stop_loss", "daily"):
        print("Usage: python run.py [stop_loss|daily]")
        sys.exit(1)

    mode = sys.argv[1]
    log.info(f"Run started. Mode: {mode}. Paper trading: {config.PAPER_TRADING}")

    if mode == "stop_loss":
        run_stop_loss_check()
    elif mode == "daily":
        run_daily_check()

    log.info("Run complete.")


if __name__ == "__main__":
    main()
