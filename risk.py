"""
Position sizing.

Sizing is always computed from *cash*, never buying_power, so the bot can
never spend borrowed/margin money -- only money that is actually sitting in
the account (including whatever you've deposited recently).
"""


def position_size_dollars(
    cash_available: float,
    portfolio_value: float,
    high_conviction: bool,
    normal_pct: float,
    cash_floor_pct: float,
) -> float:
    floor = portfolio_value * cash_floor_pct
    usable_cash = max(0.0, cash_available - floor)

    if usable_cash <= 0:
        return 0.0

    if high_conviction:
        # Deploy the full usable cash buffer into this one high-conviction trade.
        return usable_cash

    target = portfolio_value * normal_pct
    return min(target, usable_cash)
