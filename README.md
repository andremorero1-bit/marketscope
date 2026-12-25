# MarketScope

![tests](https://github.com/andremorero1-bit/marketscope/actions/workflows/tests.yml/badge.svg)

A stock market analytics dashboard built with Python and Streamlit.

**Status:** In development

![MarketScope screenshot](screenshot.png)

![DCF tab with Excel export](screenshot_dcf.png)

**Live demo:** https://marketscope.streamlit.app

## Features so far

- Interactive candlestick chart for any ticker
- 50-day moving average, volume, and RSI panels
- Total return and annualized volatility over a selectable period
- Side-by-side comparison of 2-4 tickers
- Portfolio tab: value, allocation, and performance vs. the S&P 500
- Risk metrics: Sharpe ratio, max drawdown, beta, alpha, and 1-day 95% VaR (historical and parametric)
- Correlation heatmap of holdings
- Efficient frontier optimizer (Markowitz mean-variance) with max-Sharpe and min-volatility portfolios
- Monte Carlo simulation of portfolio outcomes (1-5 year horizon) with percentile bands and probability of loss
- DCF calculator with editable assumptions and a WACC / terminal growth sensitivity table
- Historical stress tests (2008, COVID 2020, 2022) comparing your portfolio to the S&P 500
- Excel export of results from the Compare, Optimizer, DCF, and Stress Test tabs
- 15-minute cache on market data downloads
- Standalone Excel DCF model (`MarketScope_DCF.xlsx`) built with live formulas; it matches the app's DCF output on the base case and on a corner of the sensitivity table
- Excel DCF model includes a sensitivity table built with live formulas (WACC vs terminal growth) that matches the app's grid

## Findings

Observations from running the app on AAPL with its default inputs (8% FCF growth, 9% WACC, 2.5% terminal growth; market data as of Dec 19, 2026):

- **A DCF is mostly a terminal-value story.** The present value of the terminal value was 76% of enterprise value, so most of the answer rests on one assumption.
- **The output is very sensitive to its inputs.** Across WACC of 7% to 11% and terminal growth of 1.5% to 3.5%, the implied value per share ranged from about $128 to about $336 (base case: $183.94).
- **The Excel model ties out.** A standalone Excel DCF (`MarketScope_DCF.xlsx`) built with live formulas reproduces the app's base case ($183.94) and one corner of the sensitivity table ($226.56). Reconciling the two exposed a 2-cent gap: the app rounds shares outstanding to 3 decimals, while its input box only displays 2.
- **Speed.** Hand-timed with a stopwatch on the live app, four loads at the 1y period and one at 10y each took between 0.48 and 0.56 seconds.

## Methodology

- **Data:** adjusted daily prices from Yahoo Finance via `yfinance`, cached for 15 minutes.
- **Risk metrics:** annualized volatility is daily standard deviation x sqrt(252). Sharpe ratio is (annualized return - risk-free rate) / volatility. Max drawdown is measured from the running peak. Beta and alpha are measured against SPY over the selected period.
- **Value at Risk:** 1-day, 95%, computed two ways: historical (from the empirical distribution of daily returns) and parametric (normal distribution, z = 1.645).
- **Optimizer:** Markowitz mean-variance, long-only weights that sum to 1, solved with SciPy's SLSQP. It finds the max-Sharpe and min-volatility portfolios.
- **Monte Carlo:** correlated daily returns are drawn from a multivariate normal using each holding's historical mean and covariance, with current weights held fixed and a fixed random seed. Chance of loss is the share of simulations that end below the starting value.
- **DCF:** a 5-year single-stage model. Free cash flow grows at a constant rate and is discounted at the WACC. Terminal value = FCF in year 5 x (1 + g) / (WACC - g). Equity value = enterprise value - debt + cash, divided by shares outstanding. Inputs are pre-filled from Yahoo Finance and editable.
- **Stress tests:** the portfolio is run through the 2008, COVID 2020 and 2022 windows and compared with the S&P 500. Holdings that weren't trading yet in a window are left out and the rest are re-weighted.
- **Testing:** 16 pytest unit tests cover the risk module, run automatically on every push with GitHub Actions.

## Limitations

- The Monte Carlo and parametric VaR assume normally distributed returns with constant mean and covariance, which understates tail risk.
- The DCF is single-stage and very sensitive to its inputs.
- Market data comes from Yahoo Finance via `yfinance`, an unofficial source that can have gaps or errors.
- Educational only, not investment advice.

## Planned features

- MACD and Bollinger Bands

## Tech stack

Python, Streamlit, pandas, NumPy, SciPy, Plotly, yfinance

## Run it locally

    git clone https://github.com/andremorero1-bit/marketscope.git
    cd marketscope
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

## Disclaimer

For educational purposes only. Not investment advice.