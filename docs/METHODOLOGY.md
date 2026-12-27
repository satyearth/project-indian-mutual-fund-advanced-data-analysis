# Analytical Methodology

This document records the financial formulas, annualization conventions, benchmark selection rules, statistical tests, and bias controls used across the notebooks, SQL queries, and Streamlit dashboard.

---

## 1. Data Integrity and Bias Controls

- **Growth plan isolation:** Primary return, risk, and benchmark-relative calculations use **Growth option** NAVs only so distributions do not distort total returns. IDCW plans are excluded from return comparisons because reliable distribution-adjusted reinvestment histories are not consistently published across AMCs.
- **No double-counting of AUM:** AMFI daily disclosures report combined AUM across Direct, Regular, and IDCW plans at the fund-family level. Every AUM aggregation filters `fund_dedup_flag = TRUE` (one row per `amfi_ssd_fund_id`).
- **No double-counting of expenses:** Historical AMFI NAVs are already published *net of Total Expense Ratio (TER)*. Expense ratios are never subtracted again from historical NAV returns.
- **No forward filling of NAVs:** Missing holiday/gap dates are never forward-filled. Paired and benchmark-relative analyses use strict inner-join date alignment.
- **Face-value split/consolidation adjustment:** Six extreme single-day raw NAV jumps (>25%) in three Liquid/Overnight fund pairs (`112636`/`119164` Navi Liquid on `2022-11-27` 100:1 split; `140182`/`140196` Edelweiss Liquid on `2017-07-02` 1:100 consolidation; `145481`/`145486` ABSL Overnight on `2018-11-04` 1:100 consolidation) were back-adjusted for return continuity while preserving `nav_raw` and `is_fv_adjusted = TRUE`. Residual single-day moves >25% across all 1,762,160 observations equal **0**.
- **Survivorship bias mitigation:** `schemes_master` retains all 2,590 inactive/closed schemes, and the 811-scheme historical panel includes 48 inactive/merged schemes alongside stratified active Growth pairs sampled across AUM quartiles (`seed = 42`). Residual survivorship bias from pre-2016 closures is acknowledged.
- **Look-ahead bias mitigation:** Size-vs-performance tests pair *beginning-of-period* fund AUM (`2021-01-01`) with *subsequent* NAV returns (`2021-01-01` to `2026-12-24`). Performance persistence tests compare strictly non-overlapping periods (`2019-2022` vs `2023-2026`). Market stress windows use historically realized peaks and troughs for retrospective description only.

---

## 2. Annualization and Risk-Free Rate Conventions

- **Equity, Hybrid, and Market-Linked Debt:** `252` trading days per year.
- **Calendar-Day Accrual Funds (Liquid, Overnight, Money Market publishing >300 NAVs/year):** `365` calendar days per year.
- **CAGR and trailing returns:** Calendar-day exponent `365.25 / elapsed_days`. Trailing 1Y, 3Y, 5Y, and 10Y returns require observed dates within ±12 calendar days of the exact lookback anchor; otherwise they return `NaN`.
- **XIRR:** ACT/365 basis solved numerically via Brent's method (`scipy.optimize.brentq`) with Newton-Raphson fallback.
- **Risk-free rate ($R_f$):** Time-varying monthly OECD/FRED India short-term interbank/call money rate (`IRSTCI01INM156N`, 10-year mean **5.81% p.a.**), compounded to a daily rate as:
  $$r_{f,\text{daily}} = (1 + R_{f,\text{annual}})^{1 / N} - 1$$
  where $N \in \{252, 365\}$. Note: This series is a close proxy for RBI 91-day T-bill auction yields.

---

## 3. Financial Performance and Risk Formulas

Given daily returns $r_t = \text{NAV}_t / \text{NAV}_{t-1} - 1$, daily excess returns $e_t = r_t - r_{f,t}$, and annualization factor $N$:

- **Annualized Volatility:** $\sigma_{\text{ann}} = s(r_t) \cdot \sqrt{N}$ (sample std, `ddof=1`).
- **Downside Deviation:** $\sigma_d = \sqrt{\frac{1}{T}\sum_t \min(e_t, 0)^2} \cdot \sqrt{N}$.
- **Sharpe Ratio:** $\frac{\bar{e} \cdot N}{\sigma_{\text{ann}}}$. Suppressed (`NaN`) when $\sigma_{\text{ann}} < 0.5\%$ (e.g., Overnight and ultra-low-volatility Liquid funds) where a near-zero denominator produces uninformative extreme ratios.
- **Sortino Ratio:** $\frac{\bar{e} \cdot N}{\sigma_d}$. Suppressed when $\sigma_d < 0.5\%$.
- **Maximum Drawdown (MDD):** $\min_t \left(\frac{\text{NAV}_t}{\max_{s \le t} \text{NAV}_s} - 1\right)$.
  - **Drawdown Duration:** Calendar days from peak to trough.
  - **Recovery Period:** Calendar days from trough until NAV regains the prior peak (`NaN` if unrecovered as of `2026-12-24`).
- **Calmar Ratio:** $\text{CAGR} / |\text{MDD}|$ (computed only when $|\text{MDD}| > 0.5\%$).
- **Historical VaR & CVaR (95% and 99%):** Empirical 5th / 1st percentile of daily returns ($\text{VaR}_\alpha$) and mean of returns at or below $\text{VaR}_\alpha$ ($\text{CVaR}_\alpha$ / Expected Shortfall).
- **Benchmark-Relative Metrics** (computed only for categories mapped to an appropriate total-return benchmark proxy with at least **250 overlapping trading days**):
  - **Beta ($\beta$):** $\frac{\text{Cov}(e_p, e_b)}{\text{Var}(e_b)}$.
  - **Jensen's Alpha ($\alpha$):** $(\bar{e}_p - \beta \bar{e}_b) \cdot N$.
  - **Treynor Ratio:** $\frac{\bar{e}_p \cdot N}{\beta}$ (computed only when $|\beta| > 0.1$).
  - **Tracking Error (TE):** $s(r_p - r_b) \cdot \sqrt{N}$.
  - **Information Ratio (IR):** $\frac{\overline{(r_p - r_b)} \cdot N}{\text{TE}}$.
  - **Upside / Downside Capture (%):** Geometric mean monthly fund return divided by geometric mean monthly benchmark return across positive (upside) or negative (downside) benchmark months, multiplied by 100. Requires at least 12 overlapping months (≥3 up and ≥3 down).

---

## 4. Benchmark Mapping Rationale

Because official NSE Indices Total Return Index (TRI) bulk CSV feeds are restricted behind anti-bot/commercial controls, equity and equity-oriented hybrid benchmarks use real, low-TER **Direct-Plan Growth Index Funds** as transparent investable total-return proxies:

| Category | Total-Return Proxy (AMFI Code) | Price-Return Reference |
| --- | --- | --- |
| Large Cap, Index Funds, Aggressive Hybrid, BAF/DAA, Multi Asset, Equity Savings | UTI Nifty 50 Index Direct (`120716`, TER 0.22%) | NIFTY 50 |
| Large & Mid Cap | Axis Nifty 100 Index Direct (`147666`, TER 0.25%) | NIFTY 100 |
| Flexi Cap, Multi Cap, ELSS, Focused, Value/Contra | Motilal Oswal Nifty 500 Index Direct (`147625`, TER 0.23%) | NIFTY 500 |
| Mid Cap | Motilal Oswal Nifty Midcap 150 Index Direct (`147622`, TER 0.38%) | NIFTY Midcap 50 |
| Small Cap | Motilal Oswal Nifty Smallcap 250 Index Direct (`147623`, TER 0.45%) | NIFTY 500 |

Debt categories are not forced onto mismatched equity benchmarks; benchmark-relative metrics (`beta`, `jensen_alpha`, `tracking_error`, `information_ratio`) remain `NaN` for Debt schemes.

---

## 5. Statistical Analysis Framework

- **Normality & variance checks:** Shapiro-Wilk / Jarque-Bera and Levene's test guide parametric vs nonparametric choices.
- **Matched Direct vs Regular tests:** Paired *t*-test, Wilcoxon signed-rank test, paired Cohen's $d$, and 2,000-resample percentile bootstrap 95% confidence intervals.
- **Cross-category comparisons:** Kruskal-Wallis *H* test (robust to skew and unequal variances) with $\varepsilon^2$ effect size, alongside Welch's ANOVA/t-tests where appropriate.
- **Multiple comparisons:** Benjamini-Hochberg False Discovery Rate (FDR) adjusted *q*-values.
- **Regression modeling:** OLS with HC3 heteroskedasticity-consistent standard errors, inspecting VIF (multicollinearity), residual normality (Jarque-Bera), Breusch-Pagan (heteroskedasticity), and Durbin-Watson (autocorrelation). Regression coefficients measure *conditional association*, not causation.
- **Performance persistence:** Non-overlapping Spearman rank correlation, quartile transition matrix (`2019-2022` vs `2023-2026`), and chi-square test of independence.
- **Market concentration:** Herfindahl-Hirschman Index ($\text{HHI} = \sum s_i^2$, where $s_i$ is AMC market share in percent, 0–10,000 scale).

---

## 6. SIP and Lump-Sum Simulation Rules

- Monthly SIP installments execute on the **first actual observed NAV date on or after** the chosen calendar day each month.
- Equivalent-capital lump sum invests the exact total cumulative SIP capital on the **first SIP trade date** so dollar-weighted exposure spans the same horizon.
- Returns are reported as both absolute gain/loss and annualized XIRR (SIP) / CAGR (lump sum). Historical simulations reflect past realized NAV paths and are *not* forecasts.

---

## 7. Category-Relative Analytical Scoring

Eligible schemes within the same SEBI category and plan (`Direct` default; ≥3 peers required) are ranked by percentile (`0–100`) on six metrics and combined via transparent weights:

| Component | Direction | Weight |
| --- | --- | --- |
| Long-term return (5Y CAGR, fallback 3Y/Full) | Higher is better | 25% |
| Sharpe ratio | Higher is better | 25% |
| Maximum drawdown | Smaller loss is better | 15% |
| Annualized volatility | Lower is better | 10% |
| Applicable TER | Lower is better | 15% |
| Rolling 3Y median return (fallback 1Y) | Higher is better | 10% |

Weights are renormalized row-wise if a component is unavailable (minimum 60% weight availability required). Sensitivity analysis tests four alternative weight vectors (`Return-Tilted`, `Risk-Control-Tilted`, `Cost-Tilted`, `Equal-Weight`) via Spearman rank correlation and Top-3 overlap. Scores summarize historical relative standing only and are not personalized investment recommendations.
