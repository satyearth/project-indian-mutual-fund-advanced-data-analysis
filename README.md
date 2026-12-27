# Indian Mutual Fund — Advanced Data Analysis

A reproducible, end-to-end financial data analysis of the Indian mutual fund industry built with Python, DuckDB SQL, statistical modeling, and an interactive Streamlit dashboard. The project examines market structure, expense ratios, Direct versus Regular plans, risk-adjusted returns, performance persistence, and historical SIP versus lump-sum outcomes across **11,435 schemes** and **10 years of daily AMFI NAV data (December 2016 – December 2026)**.

## Dataset

All data comes from real, verifiable public disclosures and statistical series. No synthetic or fabricated observations are used.

- **Scheme universe (`schemes_master`):** 11,435 standard mutual fund schemes across 66 AMCs (8,845 active, 2,590 inactive; 163 SIFs excluded). Deduplicated to **2,153 unique fund families** totaling **₹90.66 lakh crore** in AUM (December 2026).
- **Historical daily NAV panel (`nav_daily`):** **1,762,160 daily observations** for 811 stratified Growth schemes across 25 SEBI categories and 40 AMCs (`2016-12-23` to `2026-12-24`), including 48 inactive/merged schemes for survivorship awareness.
- **Historical AUM panel (`aum_monthly`):** **116,630 month-end fund-level AUM records** (`2019-02-27` to `2026-12-23`) across 2,268 unique funds.
- **Benchmarks (`benchmarks_daily`):** 7 Direct-Plan Growth index funds serving as permitted, transparent total-return proxies (AMFI NAVs). An additional 10 NSE/BSE price-return/volatility indices (`benchmarks_pri_local.parquet`) are fetched locally by `prepare_data.py` and excluded from Git redistribution due to non-commercial licensing.
- **Risk-free rate & macro (`risk_free_monthly`):** 121 monthly observations of OECD/FRED India short-term interbank/call money rates (`IRSTCI01INM156N`, 10Y mean 5.81%, CC BY 4.0) and 10Y G-Sec yield (`INDIRLTLT01STM`, CC BY 4.0). RBI repo rate and CPI YoY inflation (`Inflation_YoY_Pct`) are built locally into `macro_restricted_local.parquet` and excluded from Git redistribution.

Primary upstream sources: AMFI India (daily NAVs, `NAVAll.txt`, scheme-level AUM, TER filings), SEBI Scheme Summary Documents via TigZig MFPRO (CC0), `captn3m0/india-mutual-fund-ter-tracker` (MIT), and OECD/FRED (CC BY 4.0). Restricted non-commercial files (`aswinv90/indian-market-historical-data`) are not redistributed in Git; run `python prepare_data.py` locally to download them for personal/educational use. See [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) for full licensing and schema details.

## Tools & Technologies

- **Core Python & Data:** Python 3.12, NumPy, Pandas, PyArrow, Requests
- **Statistics & Modeling:** SciPy, Statsmodels, Scikit-learn (where analytically appropriate)
- **SQL Engine:** DuckDB (including HTTP range queries over remote Parquet)
- **Visualization:** Matplotlib, Seaborn, Plotly
- **Dashboard & Notebooks:** Streamlit, Jupyter Notebook, `nbconvert`

## Analysis

The project is organized into five fully executed notebooks, a reusable analytics module (`analytics.py`), a DuckDB SQL suite (`sql/analysis.sql`), and a six-page Streamlit dashboard (`app.py`):

1. **[01_data_collection_and_cleaning.ipynb](notebooks/01_data_collection_and_cleaning.ipynb)** — Missing-value profiling, deduplication, `NAVAll.txt` cross-checks, category harmonization, and investigation/back-adjustment of 6 confirmed 1:100 / 100:1 face-value splits/consolidations in Liquid and Overnight funds (reducing residual >25% single-day jumps to zero).
2. **[02_exploratory_data_analysis.ipynb](notebooks/02_exploratory_data_analysis.ipynb)** — Market composition by asset class and category, AMC concentration and HHI, 2019–2026 industry AUM growth, Direct vs Regular TER spreads, fund age, riskometer, and minimum investment distributions.
3. **[03_financial_performance_and_risk.ipynb](notebooks/03_financial_performance_and_risk.ipynb)** — 1Y/3Y/5Y/10Y trailing returns, volatility, downside deviation, Sharpe, Sortino, Calmar, historical VaR/CVaR, benchmark-relative beta/Jensen's alpha/tracking error/information ratio/capture ratios, drawdown curves, rolling 3Y returns, market regimes, and correlation heatmap.
4. **[04_statistical_and_advanced_analysis.ipynb](notebooks/04_statistical_and_advanced_analysis.ipynb)** — Paired Direct vs Regular hypothesis testing, TER vs 5Y return multiple OLS with HC3 robust SEs and diagnostics, beginning-of-period Jan 2021 AUM vs forward return test, Kruskal-Wallis + Benjamini-Hochberg FDR tests, non-overlapping performance persistence matrix (`2019–2022` vs `2023–2026`), SIP vs lump-sum XIRR simulations, and composite scoring sensitivity analysis.
5. **[05_sql_analysis.ipynb](notebooks/05_sql_analysis.ipynb)** — Ten DuckDB SQL queries using CTEs, joins, window functions, `LAG`/`LEAD`, rolling volatility, `NTILE`, `PERCENT_RANK`, and conditional aggregation, cross-checked against Python outputs.

## Key Findings

- **Rapid, top-heavy yet competitive growth:** Deduplicated industry AUM grew from **₹15.24 lakh crore** (Feb 2019) to **₹90.66 lakh crore** (Dec 2026), a **25.6% CAGR**. The top 4 AMCs manage **48.1%** of assets (top 10: **74.5%**), while the industry HHI is **769.6** (below the 1,500 threshold for moderate concentration).
- **Direct plans consistently beat Regular plans:** Across **378 matched active fund pairs** over 5 years, Direct plans outperformed in **378 of 378 pairs (100.0%)** by an average of **+0.897% p.a.** (95% bootstrap CI: `[0.846%, 0.947%]`, paired *t* = 34.33, *p* = 4.6 × 10⁻¹¹⁸, Cohen's *d* = **1.77**).
- **TER vs return requires controlling for AUM:** Among 151 active Equity Direct funds, lower current TER correlates with higher 5Y return (*r* = **-0.239**, *p* = 0.003). After controlling for `log(AUM)` and fund age in OLS (HC3 SEs), the TER coefficient becomes statistically insignificant (*p* = 0.696), reflecting SEBI's telescopic TER slab caps where past winners grow larger and carry lower current TERs.
- **No significant size advantage without look-ahead bias:** Jan 2021 AUM shows no statistically significant relationship with subsequent 2021–2026 returns (*N* = 136 Direct Equity funds, Spearman *ρ* = **-0.073**, *p* = 0.398).
- **Weak winner persistence:** Comparing non-overlapping periods (`2019–2022` vs `2023–2026`, *N* = 127 Direct Equity funds), only **23.5%** of prior top-quartile funds remained in the top quartile (below the 25% random baseline), and quartile independence cannot be rejected (*χ²* = 12.96, *p* = 0.164).
- **Historical SIP vs lump sum (Nifty 50 TR proxy, Dec 2016 – Dec 2026):** Investing ₹10,000/month (**₹12.10 lakh** total over 121 installments) grew to **₹22.13 lakh** (**11.55% XIRR**). Deploying the same capital as a lump sum on day one grew to **₹42.06 lakh** (**13.27% CAGR**).

More detailed analysis and caveats are in [docs/BUSINESS_INSIGHTS.md](docs/BUSINESS_INSIGHTS.md).

## Visualizations

Selected analytical charts exported from the notebooks are stored in `visuals/`, with interactive views in the Streamlit dashboard.

| Market Composition | AMC Concentration & HHI |
| --- | --- |
| ![Market composition by asset class and category](visuals/02_market_composition_aum.png) | ![Top 15 AMCs Pareto chart](visuals/03_amc_concentration_pareto.png) |

| Risk-Return Frontier | Underwater Drawdowns |
| --- | --- |
| ![Risk-return scatter plot](visuals/07_risk_return_scatter.png) | ![Drawdown curves](visuals/09_drawdown_curves.png) |

| Direct vs Regular Paired Gap | Performance Persistence Matrix |
| --- | --- |
| ![Direct vs Regular paired comparison](visuals/12_direct_vs_regular_paired.png) | ![Performance persistence matrix](visuals/14_persistence_matrix.png) |

| Interactive Dashboard — Executive Overview | SIP & Lump-Sum Simulator |
| --- | --- |
| ![Streamlit Executive Overview](visuals/screenshots/01_executive_overview.png) | ![Streamlit SIP Simulator](visuals/screenshots/02_sip_simulator.png) |

## Project Structure

```text
project-indian-mutual-fund-advanced-data-analysis/
├── data/
│   ├── raw/                     # Permitted AMFI, TER & OECD/FRED raw files
│   └── cleaned/                 # Parquet datasets (ZSTD), metrics, scores & quality report
├── notebooks/
│   ├── 01_data_collection_and_cleaning.ipynb
│   ├── 02_exploratory_data_analysis.ipynb
│   ├── 03_financial_performance_and_risk.ipynb
│   ├── 04_statistical_and_advanced_analysis.ipynb
│   └── 05_sql_analysis.ipynb
├── sql/
│   └── analysis.sql             # 10 reproducible DuckDB SQL analytical queries
├── visuals/
│   ├── *.png                    # 16 publication-quality charts from notebooks
│   └── screenshots/             # Dashboard screenshots
├── docs/
│   ├── DATA_DICTIONARY.md
│   ├── METHODOLOGY.md
│   └── BUSINESS_INSIGHTS.md
├── prepare_data.py              # Reproducible data download & cleaning pipeline
├── analytics.py                 # Financial, statistical, SIP/XIRR & scoring helpers
├── app.py                       # Interactive 6-page Streamlit dashboard
├── requirements.txt
├── .gitignore
└── README.md
```

## Getting Started

Clone the repository, create a Python 3.12 virtual environment, and install dependencies:

```bash
git clone https://github.com/satyearth/project-indian-mutual-fund-advanced-data-analysis.git
cd project-indian-mutual-fund-advanced-data-analysis

python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

The cleaned datasets are already included so you can launch the dashboard immediately:

```bash
streamlit run app.py
```

To rebuild all cleaned datasets, derived metrics, and scores (and download restricted non-commercial index/macro files locally):

```bash
python prepare_data.py
```

To re-execute any notebook:

```bash
jupyter nbconvert --to notebook --execute --inplace notebooks/05_sql_analysis.ipynb
```

## Documentation

- [Data Dictionary](docs/DATA_DICTIONARY.md) — Sources, licensing, column definitions, and data limitations
- [Methodology](docs/METHODOLOGY.md) — Financial formulas, annualization rules, benchmark proxies, statistical framework, and scoring weights
- [Business Insights](docs/BUSINESS_INSIGHTS.md) — Verified empirical findings, practical implications, and caveats

*Disclaimer: This project is strictly for educational and research purposes. Historical returns and analytical scores do not predict future performance and do not constitute personalized financial advice.*
