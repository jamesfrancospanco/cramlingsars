"""
Configuration for the trading bot.
All values are loaded from environment variables (see .env.example),
so you never hardcode API keys into the code itself.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- Alpaca credentials ---
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")
PAPER_TRADING = os.getenv("PAPER_TRADING", "true").lower() == "true"

# --- Universe: which tickers the bot watches ---
TICKERS = [t.strip().upper() for t in os.getenv("TICKERS", "AAPL,MSFT,SPY").split(",") if t.strip()]

# --- Strategy parameters ---
SHORT_MA_WINDOW = int(os.getenv("SHORT_MA_WINDOW", 20))       # days
LONG_MA_WINDOW = int(os.getenv("LONG_MA_WINDOW", 50))         # days
BREAKOUT_LOOKBACK_DAYS = int(os.getenv("BREAKOUT_LOOKBACK_DAYS", 63))  # ~3 trading months
VOLUME_SPIKE_MULTIPLIER = float(os.getenv("VOLUME_SPIKE_MULTIPLIER", 2.0))

# --- Risk / position sizing ---
NORMAL_POSITION_PCT = float(os.getenv("NORMAL_POSITION_PCT", 0.12))   # 12% of portfolio per normal buy
STOP_LOSS_PCT = float(os.getenv("STOP_LOSS_PCT", 0.08))               # 8% stop-loss
TAKE_PROFIT_PCT = os.getenv("TAKE_PROFIT_PCT")                         # e.g. "0.20"; leave unset to disable
TAKE_PROFIT_PCT = float(TAKE_PROFIT_PCT) if TAKE_PROFIT_PCT else None
CASH_FLOOR_PCT = float(os.getenv("CASH_FLOOR_PCT", 0.0))               # kept at 0 per your call

# --- Minimum dollar size to bother trading (avoids dust orders) ---
MIN_TRADE_DOLLARS = float(os.getenv("MIN_TRADE_DOLLARS", 1.00))

# --- Timing ---
STOP_LOSS_CHECK_INTERVAL_SECONDS = int(os.getenv("STOP_LOSS_CHECK_INTERVAL_SECONDS", 5 * 60))   # every 5 min
SIGNAL_CHECK_INTERVAL_SECONDS = int(os.getenv("SIGNAL_CHECK_INTERVAL_SECONDS", 24 * 60 * 60))   # once a day

# --- History fetched per ticker (calendar days, not trading days) ---
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", 250))

# NOTE on leverage safety: the bot sizes every trade off account.cash (actual
# settled + unsettled cash), never account.buying_power (which includes the
# margin multiplier). That is what keeps it from ever borrowing, even though
# the Alpaca account itself is margin-enabled for faster cash recycling.
