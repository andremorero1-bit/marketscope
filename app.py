import streamlit as st             # builds the web app
import yfinance as yf              # downloads stock data
import pandas as pd                # tables and data handling
import plotly.graph_objects as go  # makes interactive charts
from plotly.subplots import make_subplots  # stacks charts vertically
from marketscope import risk               # shared, tested risk math

@st.cache_data(ttl=900, show_spinner=False)
def _cached_download(*args, **kwargs):
    return yf.download(*args, **kwargs)


def cached_download(*args, **kwargs):
    df = _cached_download(*args, **kwargs)
    if df is None or df.empty:
        _cached_download.clear()  # don't keep a failed result
    return df


@st.cache_data(ttl=900, show_spinner=False)
def _cached_history(ticker, period):
    return yf.Ticker(ticker).history(period=period)


def cached_history(ticker, period):
    df = _cached_history(ticker, period)
    if df is None or df.empty:
        _cached_history.clear()
    return df

import io


def to_excel_bytes(sheets):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            keep_index = not isinstance(df.index, pd.RangeIndex)
            df.to_excel(writer, sheet_name=name, index=keep_index)
    return buf.getvalue()


def excel_button(label, file_name, sheets):
    st.download_button(
        label,
        data=to_excel_bytes(sheets),
        file_name=file_name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

st.title("MarketScope")


# One time-period dropdown shared by all tabs
period = st.selectbox("Time period", ["6mo", "1y", "5y", "10y"], index=1)

tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["Explorer", "Compare", "Portfolio", "Optimizer", "Monte Carlo", "DCF", "Stress Test"])

# ---------------- TAB 1: single-stock explorer ----------------
with tab1:
    ticker = st.text_input("Enter a ticker", value="AAPL").upper()
    data = cached_history(ticker, period)

    if data.empty:
        st.error("No data found. Check the ticker symbol.")
    else:
        data["MA50"] = data["Close"].rolling(window=50).mean()
        data["Return"] = data["Close"].pct_change()

        total_return = data["Close"].iloc[-1] / data["Close"].iloc[0] - 1
        volatility = risk.annualized_volatility(data["Return"])

        # RSI (14-day)
        delta = data["Close"].diff()
        gain = delta.clip(lower=0).rolling(window=14).mean()
        loss = (-delta.clip(upper=0)).rolling(window=14).mean()
        data["RSI"] = 100 - (100 / (1 + gain / loss))

        col1, col2 = st.columns(2)
        col1.metric("Total return", f"{total_return:.1%}")
        col2.metric("Annualized volatility", f"{volatility:.1%}")

        fig = make_subplots(
            rows=3, cols=1, shared_xaxes=True,
            row_heights=[0.6, 0.2, 0.2], vertical_spacing=0.03,
        )
        fig.add_trace(go.Candlestick(
            x=data.index,
            open=data["Open"], high=data["High"],
            low=data["Low"], close=data["Close"],
            name="Price"
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=data.index, y=data["MA50"], name="50-day MA"
        ), row=1, col=1)
        fig.add_trace(go.Bar(
            x=data.index, y=data["Volume"], name="Volume"
        ), row=2, col=1)
        fig.add_trace(go.Scatter(
            x=data.index, y=data["RSI"], name="RSI"
        ), row=3, col=1)
        fig.add_hline(y=70, line_dash="dash", row=3, col=1)
        fig.add_hline(y=30, line_dash="dash", row=3, col=1)
        fig.update_layout(xaxis_rangeslider_visible=False, height=750)
        st.plotly_chart(fig, width="stretch")

        st.dataframe(data.tail())

# ---------------- TAB 2: compare several stocks ----------------
with tab2:
    raw = st.text_input(
        "Enter 2-4 tickers, separated by commas", value="AAPL, MSFT, NVDA"
    )
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()][:4]

    if len(tickers) < 2:
        st.info("Enter at least two tickers.")
    else:
        prices = cached_download(
            tickers, period=period, auto_adjust=True, progress=False
        )["Close"]
        if isinstance(prices, pd.Series):
            prices = prices.to_frame(name=tickers[0])
        prices = prices.dropna()

        if prices.empty:
            st.error("No data found. Check the ticker symbols.")
        else:
            growth = prices / prices.iloc[0] * 100
            fig2 = go.Figure()
            for name in growth.columns:
                fig2.add_trace(go.Scatter(
                    x=growth.index, y=growth[name], name=name
                ))
            fig2.update_layout(
                yaxis_title="Growth of 100 invested", height=450
            )
            st.plotly_chart(fig2, width="stretch")

            daily = prices.pct_change().dropna()
            summary = pd.DataFrame({
                "Total return (%)": prices.iloc[-1] / prices.iloc[0] - 1,
                "Annualized volatility (%)": daily.std() * (252 ** 0.5),
            })
            st.dataframe((summary * 100).round(1))
            excel_button("Download comparison as Excel", "comparison.xlsx", {"Comparison": (summary * 100).round(1)})

# ---------------- TAB 3: portfolio ----------------
with tab3:
    raw_p = st.text_input(
        "Holdings as TICKER:SHARES, separated by commas",
        value="AAPL:10, MSFT:5, NVDA:8, KO:15",
    )
    rf = st.number_input("Risk-free rate (%)", value=4.0, step=0.25) / 100

    # Turn the text into a dictionary like {"AAPL": 10.0, "MSFT": 5.0}
    holdings = {}
    try:
        for item in raw_p.split(","):
            if item.strip():
                t, s = item.split(":")
                holdings[t.strip().upper()] = float(s)
    except ValueError:
        st.error("Use the format AAPL:10, MSFT:5")
        holdings = {}

    if holdings:
        names = list(holdings.keys())
        bench = "SPY"  # S&P 500 ETF, used as the benchmark
        all_names = list(dict.fromkeys(names + [bench]))

        px = cached_download(
            all_names, period=period, auto_adjust=True, progress=False
        )["Close"]
        if isinstance(px, pd.Series):
            px = px.to_frame(name=all_names[0])
        px = px.dropna(axis=1, how="all").dropna()

        missing = [n for n in all_names if n not in px.columns]
        if missing or px.empty:
            st.error(f"No data for: {', '.join(missing) or 'these tickers'}")
        else:
            shares = pd.Series(holdings)
            values = px[names] * shares        # dollar value of each holding
            port = values.sum(axis=1)          # total portfolio value per day

            # Risk and return metrics
            r = port.pct_change().dropna()
            total_ret = port.iloc[-1] / port.iloc[0] - 1
            vol = risk.annualized_volatility(r)
            sharpe = risk.sharpe_ratio(r, rf)
            max_dd = risk.max_drawdown(port)

            c1, c2, c3 = st.columns(3)
            c1.metric("Current value", f"${port.iloc[-1]:,.0f}")
            c2.metric("Total return", f"{total_ret:.1%}")
            c3.metric("Annualized volatility", f"{vol:.1%}")
            c4, c5 = st.columns(2)
            c4.metric("Sharpe ratio", f"{sharpe:.2f}")
            c5.metric("Max drawdown", f"{max_dd:.1%}")

            # Portfolio vs S&P 500, both rebased to 100
            fig3 = go.Figure()
            fig3.add_trace(go.Scatter(
                x=port.index, y=port / port.iloc[0] * 100, name="Portfolio"
            ))
            fig3.add_trace(go.Scatter(
                x=px.index, y=px[bench] / px[bench].iloc[0] * 100,
                name="S&P 500 (SPY)"
            ))
            fig3.update_layout(
                yaxis_title="Growth of 100 invested", height=400
            )
            st.plotly_chart(fig3, width="stretch")

            # Allocation pie chart
            latest = values.iloc[-1]
            fig4 = go.Figure(go.Pie(
                labels=latest.index, values=latest.values, hole=0.4
            ))
            fig4.update_layout(title="Allocation by current value", height=400)
            st.plotly_chart(fig4, width="stretch")
            excel_button("Download portfolio as Excel", "portfolio.xlsx", {"Summary": pd.Series({"Current value ($)": round(port.iloc[-1], 2), "Total return (%)": round(total_ret * 100, 2), "Annualized volatility (%)": round(vol * 100, 2), "Sharpe ratio": round(sharpe, 2), "Max drawdown (%)": round(max_dd * 100, 2)}, name="Value").to_frame().rename_axis("Metric"), "Holding values ($)": values.round(2).rename_axis("Date"), "Portfolio value ($)": port.round(2).rename("Value").to_frame().rename_axis("Date")})

            st.caption(
                "Assumes you held these share counts for the whole period. "
                "Sharpe = (annualized return - risk-free rate)"
                " / volatility. "
                "Educational only, not investment advice."
            )
            # ---------- Beta, alpha, and Value at Risk ----------
            bench_r = px[bench].pct_change().dropna()
            aligned = pd.concat([r, bench_r], axis=1, join="inner").dropna()
            aligned.columns = ["port", "bench"]

            # Beta = covariance(portfolio, market) / variance(market)
            beta = risk.beta(r, bench_r)
            # Alpha (annualized) = portfolio return - [rf + beta * (market return - rf)]
            alpha = (aligned["port"].mean() * 252 - rf) - beta * (
                aligned["bench"].mean() * 252 - rf
            )

            # 95% one-day VaR, as a loss on today's portfolio value
            hist_var = risk.var_historical(r)
            param_var = risk.var_parametric(r)
            current_val = port.iloc[-1]

            st.subheader("Market risk")
            m1, m2 = st.columns(2)
            m1.metric("Beta vs S&P 500", f"{beta:.2f}")
            m2.metric("Alpha (annualized)", f"{alpha:.1%}")
            v1, v2 = st.columns(2)
            v1.metric(
                "1-day VaR 95% (historical)",
                f"${hist_var * current_val:,.0f}",
                f"{hist_var:.2%} of portfolio", delta_color="off",
            )
            v2.metric(
                "1-day VaR 95% (parametric)",
                f"${param_var * current_val:,.0f}",
                f"{param_var:.2%} of portfolio", delta_color="off",
            )

            # ---------- Correlation heatmap ----------
            if len(names) >= 2:
                corr = px[names].pct_change().dropna().corr()
                fig5 = go.Figure(go.Heatmap(
                    z=corr.values, x=corr.columns, y=corr.index,
                    zmin=-1, zmax=1, colorscale="RdBu_r",
                    text=corr.round(2).values, texttemplate="%{text}",
                ))
                fig5.update_layout(
                    title="Correlation of daily returns", height=450
                )
                st.plotly_chart(fig5, width="stretch")

            st.caption(
                "VaR is a statistical estimate, not a guarantee: real losses "
                "can exceed it, especially in market crashes. Beta and alpha "
                "are measured against SPY over the selected period."
            )

           
# ---------------- TAB 4: efficient frontier optimizer ----------------
import numpy as np
from scipy.optimize import minimize

with tab4:
    raw_o = st.text_input(
        "Tickers to optimize (2-10), separated by commas",
        value="AAPL, MSFT, NVDA, KO, JPM", key="opt_tickers",
    )
    rf_o = st.number_input(
        "Risk-free rate (%)", value=4.0, step=0.25, key="opt_rf"
    ) / 100
    st.caption("Tip: use the 5y or 10y period above. 6 months is too little data.")

    tick_o = list(dict.fromkeys(
        t.strip().upper() for t in raw_o.split(",") if t.strip()
    ))[:10]

    if len(tick_o) < 2:
        st.info("Enter at least two tickers.")
    else:
        px_o = cached_download(
            tick_o, period=period, auto_adjust=True, progress=False
        )["Close"]
        if isinstance(px_o, pd.Series):
            px_o = px_o.to_frame(name=tick_o[0])
        px_o = px_o.dropna(axis=1, how="all").dropna()

        if px_o.shape[1] < 2 or len(px_o) < 60:
            st.error("Not enough data. Check the tickers or use a longer period.")
        else:
            rets = px_o.pct_change().dropna()
            names_o = list(px_o.columns)
            mu = rets.mean().values * 252      # expected annual returns
            cov = rets.cov().values * 252      # annual covariance matrix
            n = len(mu)

            def stats(w):
                return w @ mu, np.sqrt(w @ cov @ w)   # (return, volatility)

            sum_to_one = {"type": "eq", "fun": lambda w: w.sum() - 1}
            bounds = [(0, 1)] * n                      # long-only
            w0 = np.ones(n) / n

            # Max Sharpe and minimum volatility portfolios
            ms = minimize(
                lambda w: -(stats(w)[0] - rf_o) / stats(w)[1],
                w0, method="SLSQP", bounds=bounds, constraints=[sum_to_one],
            )
            mv = minimize(
                lambda w: stats(w)[1],
                w0, method="SLSQP", bounds=bounds, constraints=[sum_to_one],
            )
            w_ms, w_mv = ms.x, mv.x

            # Efficient frontier: lowest volatility for each target return
            f_vol, f_ret = [], []
            for t in np.linspace(stats(w_mv)[0], mu.max(), 30):
                res = minimize(
                    lambda w: stats(w)[1], w0, method="SLSQP", bounds=bounds,
                    constraints=[sum_to_one,
                                 {"type": "eq", "fun": lambda w, t=t: w @ mu - t}],
                )
                if res.success:
                    f_vol.append(stats(res.x)[1])
                    f_ret.append(t)

            # 4,000 random portfolios for the background cloud
            rng = np.random.default_rng(42)
            W = rng.dirichlet(np.ones(n), 4000)
            R = W @ mu
            V = np.sqrt(np.einsum("ij,jk,ik->i", W, cov, W))
            S = (R - rf_o) / V

            fig6 = go.Figure()
            fig6.add_trace(go.Scatter(
                x=V, y=R, mode="markers", name="Random portfolios",
                marker=dict(color=S, colorscale="Viridis", size=5,
                            colorbar=dict(title="Sharpe")),
            ))
            fig6.add_trace(go.Scatter(
                x=f_vol, y=f_ret, mode="lines", name="Efficient frontier",
                line=dict(width=3),
            ))
            for label, w in [("Max Sharpe", w_ms), ("Min volatility", w_mv)]:
                ret, vol = stats(w)
                fig6.add_trace(go.Scatter(
                    x=[vol], y=[ret], mode="markers", name=label,
                    marker=dict(size=16, symbol="star",
                                line=dict(width=1, color="black")),
                ))
            fig6.update_layout(
                xaxis_title="Annualized volatility",
                yaxis_title="Annualized return",
                xaxis_tickformat=".0%", yaxis_tickformat=".0%", height=500,
            )
            st.plotly_chart(fig6, width="stretch")

            # Weights and summary table
            weights = pd.DataFrame(
                {"Max Sharpe": w_ms, "Min volatility": w_mv}, index=names_o
            )
            st.subheader("Optimal weights (%)")
            st.dataframe((weights * 100).round(1))

            summary_o = pd.DataFrame({
                label: {
                    "Expected return": stats(w)[0],
                    "Volatility": stats(w)[1],
                    "Sharpe ratio": (stats(w)[0] - rf_o) / stats(w)[1],
                }
                for label, w in [("Max Sharpe", w_ms), ("Min volatility", w_mv)]
            })
            st.dataframe(summary_o.round(3))
            excel_button("Download optimizer results as Excel", "optimizer_results.xlsx", {"Weights (%)": (weights * 100).round(1), "Summary": summary_o.round(3)})

            st.caption(
                "Mean-variance optimization (Markowitz), long-only. Expected "
                "returns are estimated from past data, which is noisy, so "
                "results are in-sample and not a forecast. Educational only, "
                "not investment advice."
            ) 


# ---------------- TAB 5: Monte Carlo simulation ----------------
with tab5:
    raw_m = st.text_input(
        "Holdings as TICKER:SHARES, separated by commas",
        value="AAPL:10, MSFT:5, NVDA:8, KO:15", key="mc_holdings",
    )
    years = st.slider("Forecast horizon (years)", 1, 5, 1, key="mc_years")
    n_sims = st.select_slider(
        "Number of simulations", options=[500, 1000, 2000, 5000],
        value=1000, key="mc_sims",
    )
    st.caption("Tip: use the 5y or 10y period above so the estimates are stable.")

    hold_m = {}
    try:
        for item in raw_m.split(","):
            if item.strip():
                t, s = item.split(":")
                hold_m[t.strip().upper()] = float(s)
    except ValueError:
        st.error("Use the format AAPL:10, MSFT:5")
        hold_m = {}

    if len(hold_m) >= 1:
        names_m = list(hold_m.keys())
        px_m = cached_download(
            names_m, period=period, auto_adjust=True, progress=False
        )["Close"]
        if isinstance(px_m, pd.Series):
            px_m = px_m.to_frame(name=names_m[0])
        px_m = px_m.dropna(axis=1, how="all").dropna()

        if px_m.empty or len(px_m) < 60:
            st.error("Not enough data. Check the tickers or use a longer period.")
        else:
            names_m = list(px_m.columns)
            shares_m = pd.Series(hold_m)[names_m]
            start_val = float((px_m.iloc[-1] * shares_m).sum())
            w_m = (px_m.iloc[-1] * shares_m) / start_val   # current weights

            rets_m = px_m.pct_change().dropna()
            mean_d = rets_m.mean().values                  # daily mean returns
            cov_d = rets_m.cov().values                    # daily covariance
            days = 252 * years

            # Simulate correlated daily returns, hold weights fixed
            rng = np.random.default_rng(7)
            draws = rng.multivariate_normal(mean_d, cov_d, size=(n_sims, days))
            port_daily = draws @ w_m.values                # (sims, days)
            paths = start_val * np.cumprod(1 + port_daily, axis=1)
            paths = np.hstack([np.full((n_sims, 1), start_val), paths])

            end = paths[:, -1]
            p5, p50, p95 = np.percentile(end, [5, 50, 95])
            prob_loss = (end < start_val).mean()

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Starting value", f"${start_val:,.0f}")
            c2.metric("Median ending", f"${p50:,.0f}")
            c3.metric("5th percentile", f"${p5:,.0f}")
            c4.metric("95th percentile", f"${p95:,.0f}")
            st.metric("Chance of loss", f"{prob_loss:.0%}")

            x = np.arange(days + 1)
            fig7 = go.Figure()
            for i in range(min(100, n_sims)):             # 100 sample paths
                fig7.add_trace(go.Scatter(
                    x=x, y=paths[i], mode="lines", showlegend=False,
                    line=dict(width=0.6, color="rgba(100,140,200,0.25)"),
                ))
            for q, label in [(5, "5th percentile"), (50, "Median"), (95, "95th percentile")]:
                fig7.add_trace(go.Scatter(
                    x=x, y=np.percentile(paths, q, axis=0), mode="lines",
                    name=label, line=dict(width=3),
                ))
            fig7.update_layout(
                xaxis_title="Trading days ahead",
                yaxis_title="Portfolio value ($)", height=500,
            )
            st.plotly_chart(fig7, width="stretch")

            st.caption(
                "Simulates correlated daily returns drawn from a normal "
                "distribution fitted to past data, with fixed weights and no "
                "rebalancing. Real markets have fatter tails, so extreme "
                "outcomes are understated. A scenario tool, not a forecast. "
                "Educational only, not investment advice."
            )

 
# ---------------- TAB 6: DCF calculator ----------------
with tab6:
    st.subheader("Discounted Cash Flow (DCF) calculator")
    dcf_t = st.text_input("Ticker to value", value="AAPL", key="dcf_ticker").upper()

    # Pull starting numbers from Yahoo Finance to pre-fill the inputs
    default_fcf, default_shares, default_debt, default_cash, default_price = 100.0, 10.0, 0.0, 0.0, 0.0
    try:
        tk = yf.Ticker(dcf_t)
        cf = tk.cashflow
        if "Free Cash Flow" in cf.index:
            default_fcf = float(cf.loc["Free Cash Flow"].dropna().iloc[0]) / 1e9
        info = tk.info
        default_shares = float(info.get("sharesOutstanding", 0)) / 1e9 or default_shares
        default_debt = float(info.get("totalDebt", 0)) / 1e9
        default_cash = float(info.get("totalCash", 0)) / 1e9
        default_price = float(info.get("currentPrice", 0) or 0)
        st.caption(f"Inputs pre-filled from Yahoo Finance for {dcf_t}. Edit any of them.")
    except Exception:
        st.warning("Couldn't load company data. Enter the numbers manually.")

    c1, c2, c3 = st.columns(3)
    fcf0 = c1.number_input("Latest free cash flow ($B)", value=round(default_fcf, 2), key="dcf_fcf")
    shares = c2.number_input("Shares outstanding (B)", value=round(default_shares, 3), key="dcf_shares")
    debt = c3.number_input("Total debt ($B)", value=round(default_debt, 2), key="dcf_debt")
    c4, c5, c6 = st.columns(3)
    cash = c4.number_input("Cash ($B)", value=round(default_cash, 2), key="dcf_cash")
    growth = c5.number_input("FCF growth, years 1-5 (%)", value=8.0, step=0.5, key="dcf_g") / 100
    wacc = c6.number_input("Discount rate / WACC (%)", value=9.0, step=0.5, key="dcf_wacc") / 100
    term_g = st.number_input("Terminal growth rate (%)", value=2.5, step=0.25, key="dcf_tg") / 100

    def dcf_value(g, w, tg):
        out = risk.dcf_value(fcf0, g, w, tg, debt, cash, shares)
        return out["flows"], out["pv_flows"], out["pv_terminal"], out["ev"], out["per_share"]
    if wacc <= term_g:
        st.error("The discount rate must be higher than the terminal growth rate.")
    elif shares <= 0:
        st.error("Shares outstanding must be above zero.")
    else:
        flows, pv_flows, pv_term, ev, per_share = dcf_value(growth, wacc, term_g)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Enterprise value", f"${ev:,.0f}B")
        m2.metric("PV of terminal value", f"${pv_term:,.0f}B", f"{pv_term / ev:.0%} of EV", delta_color="off")
        m3.metric("Implied value / share", f"${per_share:,.2f}")
        if default_price > 0:
            m4.metric("Current price", f"${default_price:,.2f}", f"{per_share / default_price - 1:+.0%} vs. implied", delta_color="off")

        proj = pd.DataFrame({
            "Year": range(1, 6),
            "Free cash flow ($B)": flows,
            "Discount factor": [1 / (1 + wacc) ** t for t in range(1, 6)],
        })
        proj["PV of FCF ($B)"] = proj["Free cash flow ($B)"] * proj["Discount factor"]
        st.dataframe(proj.round(3), hide_index=True)

        # Sensitivity table: value per share across WACC and terminal growth
        st.subheader("Sensitivity: implied value per share")
        waccs = [wacc + d for d in (-0.02, -0.01, 0, 0.01, 0.02)]
        tgs = [term_g + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
        grid = pd.DataFrame(
            [[dcf_value(growth, w, tg)[4] if w > tg else float("nan") for tg in tgs] for w in waccs],
            index=[f"WACC {w:.1%}" for w in waccs],
            columns=[f"TG {tg:.1%}" for tg in tgs],
        )
        st.dataframe(grid.round(2))

        excel_button("Download DCF as Excel", f"{dcf_t}_dcf.xlsx", {"Projection": proj.round(3), "Sensitivity": grid.round(2)})

        st.caption(
            "Simple 5-year, single-stage DCF with a Gordon growth terminal value. "
            "Results are very sensitive to the growth and discount-rate inputs, "
            "which is why the table above matters. Educational only, not investment advice."
        )           


# ---------------- TAB 7: historical stress tests ----------------
with tab7:
    st.subheader("Historical stress tests")
    raw_s = st.text_input(
        "Holdings as TICKER:SHARES, separated by commas",
        value="AAPL:10, MSFT:5, NVDA:8, KO:15", key="st_holdings",
    )

    hold_s = {}
    try:
        for item in raw_s.split(","):
            if item.strip():
                t, s = item.split(":")
                hold_s[t.strip().upper()] = float(s)
    except ValueError:
        st.error("Use the format AAPL:10, MSFT:5")
        hold_s = {}

    if hold_s:
        names_s = list(hold_s.keys())
        shares_s = pd.Series(hold_s)

        # Current prices give today's weights
        cur = cached_download(names_s, period="5d", auto_adjust=True, progress=False)["Close"]
        if isinstance(cur, pd.Series):
            cur = cur.to_frame(name=names_s[0])
        cur = cur.dropna(axis=1, how="all").ffill().iloc[-1]
        names_s = [n for n in names_s if n in cur.index]

        if not names_s:
            st.error("No data found. Check the tickers.")
        else:
            value_now = (cur[names_s] * shares_s[names_s])
            total_now = float(value_now.sum())
            w_now = value_now / total_now

            scenarios = {
                "2008 financial crisis (Oct 2007 - Mar 2009)": ("2007-10-09", "2009-03-09"),
                "COVID crash (Feb - Mar 2020)": ("2020-02-19", "2020-03-23"),
                "2022 bear market (Jan - Oct 2022)": ("2022-01-03", "2022-10-12"),
            }

            def replay(start, end):
                end_excl = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                tickers = list(dict.fromkeys(names_s + ["SPY"]))
                px = cached_download(tickers, start=start, end=end_excl,
                                 auto_adjust=True, progress=False)["Close"]
                if isinstance(px, pd.Series):
                    px = px.to_frame(name=tickers[0])
                px = px.dropna(axis=1, how="all")
                if px.empty or "SPY" not in px.columns:
                    return None
                ok = [n for n in names_s if n in px.columns and pd.notna(px[n].iloc[0])]
                if not ok:
                    return None
                px = px.ffill()
                wk = w_now[ok] / w_now[ok].sum()          # re-weight what existed
                path = (px[ok] / px[ok].iloc[0]) @ wk * 100
                spy = px["SPY"] / px["SPY"].iloc[0] * 100
                return {
                    "path": path, "spy": spy,
                    "missing": [n for n in names_s if n not in ok],
                    "worst": (px[ok].iloc[-1] / px[ok].iloc[0] - 1).idxmin(),
                    "worst_ret": float((px[ok].iloc[-1] / px[ok].iloc[0] - 1).min()),
                }

            results = {label: replay(*dates) for label, dates in scenarios.items()}

            rows = []
            for label, r_ in results.items():
                if r_ is None:
                    rows.append({"Scenario": label, "Portfolio": "no data"})
                    continue
                pr = r_["path"].iloc[-1] / 100 - 1
                sr = r_["spy"].iloc[-1] / 100 - 1
                dd = (r_["path"] / r_["path"].cummax() - 1).min()
                rows.append({
                    "Scenario": label,
                    "Portfolio return": f"{pr:.1%}",
                    "S&P 500 return": f"{sr:.1%}",
                    "Max drawdown": f"{dd:.1%}",
                    f"Impact on ${total_now:,.0f}": f"${total_now * pr:,.0f}",
                    "Worst holding": f"{r_['worst']} ({r_['worst_ret']:.0%})",
                })

            st.dataframe(pd.DataFrame(rows).set_index("Scenario"))
            excel_button("Download stress tests as Excel", "stress_tests.xlsx", {"Stress tests": pd.DataFrame(rows).set_index("Scenario")})

            pick = st.selectbox("Chart a scenario", list(scenarios.keys()), key="st_pick")
            r_ = results[pick]
            if r_ is None:
                st.warning("No data for this scenario with these tickers.")
            else:
                if r_["missing"]:
                    st.info("Not trading yet in this window, so left out and the rest "
                            f"re-weighted: {', '.join(r_['missing'])}")
                figs = go.Figure()
                figs.add_trace(go.Scatter(x=r_["path"].index, y=r_["path"], name="Your portfolio"))
                figs.add_trace(go.Scatter(x=r_["spy"].index, y=r_["spy"], name="S&P 500 (SPY)"))
                figs.update_layout(yaxis_title="Growth of 100 invested", height=450)
                st.plotly_chart(figs, width="stretch")

            st.caption(
                "Applies today's portfolio weights to historical price moves "
                "(buy and hold, no rebalancing, dividends included). A past crash "
                "is one scenario, not a forecast. Educational only, not investment advice."
            )