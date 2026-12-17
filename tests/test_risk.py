import numpy as np
import pandas as pd
import pytest

from marketscope.risk import (
    annualized_volatility, sharpe_ratio, max_drawdown,
    beta, var_historical, var_parametric, dcf_value,
)


def random_returns(seed=0, mean=0.0005, std=0.01, n=500):
    return pd.Series(np.random.default_rng(seed).normal(mean, std, n))


# ---------- volatility ----------
def test_volatility_of_constant_returns_is_zero():
    assert annualized_volatility(pd.Series([0.01] * 100)) == pytest.approx(0, abs=1e-12)


def test_volatility_scales_with_returns():
    r = random_returns()
    assert annualized_volatility(2 * r) == pytest.approx(2 * annualized_volatility(r))


# ---------- Sharpe ----------
def test_sharpe_is_zero_when_rf_equals_annual_return():
    r = random_returns()
    assert sharpe_ratio(r, rf=r.mean() * 252) == pytest.approx(0, abs=1e-9)


def test_sharpe_positive_for_positive_mean_and_zero_rf():
    assert sharpe_ratio(random_returns(mean=0.001), rf=0.0) > 0


# ---------- max drawdown ----------
def test_max_drawdown_known_value():
    # peak 120, trough 60 -> -50%
    assert max_drawdown(pd.Series([100, 120, 60, 90])) == pytest.approx(-0.5)


def test_max_drawdown_is_zero_for_rising_prices():
    assert max_drawdown(pd.Series([100, 101, 105, 110])) == pytest.approx(0)


# ---------- beta ----------
def test_beta_of_market_against_itself_is_one():
    m = random_returns(seed=1)
    assert beta(m, m) == pytest.approx(1.0)


def test_beta_of_doubled_market_is_two():
    m = random_returns(seed=1)
    assert beta(2 * m, m) == pytest.approx(2.0)


# ---------- Value at Risk ----------
def test_historical_var_known_value():
    # returns evenly spread from -10% to +10%: the 5th percentile is -9%
    r = pd.Series(np.linspace(-0.10, 0.10, 201))
    assert var_historical(r, 0.95) == pytest.approx(0.09)


def test_parametric_var_zero_mean_equals_z_times_std():
    r = pd.Series(np.linspace(-0.10, 0.10, 201))  # mean is 0
    assert var_parametric(r) == pytest.approx(1.645 * r.std(), abs=1e-9)


# ---------- DCF ----------
def test_dcf_zero_growth_perpetuity_equals_fcf_over_rate():
    # $100 forever at a 10% discount rate is worth exactly $1,000
    out = dcf_value(fcf0=100, growth=0, wacc=0.10, term_g=0,
                    debt=0, cash=0, shares=1)
    assert out["ev"] == pytest.approx(1000)


def test_dcf_value_per_share_after_debt_and_cash():
    out = dcf_value(fcf0=100, growth=0, wacc=0.10, term_g=0,
                    debt=200, cash=50, shares=10)
    assert out["per_share"] == pytest.approx(85)  # (1000 - 200 + 50) / 10


def test_dcf_higher_wacc_lowers_value():
    low = dcf_value(100, 0.08, 0.08, 0.025, 0, 0, 1)["per_share"]
    high = dcf_value(100, 0.08, 0.10, 0.025, 0, 0, 1)["per_share"]
    assert high < low


def test_dcf_rejects_wacc_at_or_below_terminal_growth():
    with pytest.raises(ValueError):
        dcf_value(100, 0.08, 0.02, 0.025, 0, 0, 1)