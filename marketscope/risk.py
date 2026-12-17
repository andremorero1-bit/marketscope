"""Core risk and valuation math used by the MarketScope app."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252
Z_95 = 1.645  # z-score for a 95% one-sided confidence level


def annualized_volatility(returns: pd.Series) -> float:
    """Standard deviation of daily returns, scaled to a year."""
    return returns.std() * np.sqrt(TRADING_DAYS)


def sharpe_ratio(returns: pd.Series, rf: float = 0.0) -> float:
    """(Annualized return - risk-free rate) / annualized volatility."""
    return (returns.mean() * TRADING_DAYS - rf) / annualized_volatility(returns)


def max_drawdown(prices: pd.Series) -> float:
    """Worst peak-to-trough fall, as a negative fraction (-0.5 = -50%)."""
    return (prices / prices.cummax() - 1).min()


def beta(asset_returns: pd.Series, bench_returns: pd.Series) -> float:
    """Covariance of the asset with the market divided by market variance."""
    both = pd.concat([asset_returns, bench_returns], axis=1, join="inner").dropna()
    both.columns = ["asset", "bench"]
    return both["asset"].cov(both["bench"]) / both["bench"].var()


def var_historical(returns: pd.Series, level: float = 0.95) -> float:
    """One-day Value at Risk from the empirical return distribution."""
    return -returns.quantile(1 - level)


def var_parametric(returns: pd.Series, z: float = Z_95) -> float:
    """One-day Value at Risk assuming normally distributed returns."""
    return -(returns.mean() - z * returns.std())


def dcf_value(fcf0, growth, wacc, term_g, debt, cash, shares, years=5):
    """Simple single-stage DCF with a Gordon growth terminal value."""
    if wacc <= term_g:
        raise ValueError("wacc must be greater than terminal growth")
    flows = [fcf0 * (1 + growth) ** t for t in range(1, years + 1)]
    pv_flows = sum(f / (1 + wacc) ** t for t, f in enumerate(flows, start=1))
    terminal = flows[-1] * (1 + term_g) / (wacc - term_g)
    pv_terminal = terminal / (1 + wacc) ** years
    ev = pv_flows + pv_terminal
    equity = ev - debt + cash
    return {
        "flows": flows,
        "pv_flows": pv_flows,
        "pv_terminal": pv_terminal,
        "ev": ev,
        "per_share": equity / shares,
    }