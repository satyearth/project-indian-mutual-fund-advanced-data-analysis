# Data Dictionary

All datasets are sourced from real, verifiable Indian financial disclosures and public statistical series. No synthetic, simulated, or fabricated market observations are used anywhere in this project.

**Observation Window:**
- Full scheme universe snapshot: `2026-12-23` to `2026-12-24` (AMFI daily filings & live `NAVAll.txt`)
- Historical daily NAV panel: `2016-12-23` to `2026-12-24` (10 full calendar years)
- Historical month-end AUM panel: `2019-02-27` to `2026-12-23`
- Risk-free rate & macro series: `2016-12` to `2026-12` (121 monthly observations)

---

## Sources, Licensing, and Attribution

| Dataset | Upstream Origin | Delivery / Format | Redistribution & License | Download Date |
| --- | --- | --- | --- | --- |
| `scheme_details_latest.parquet` | AMFI India & SEBI Scheme Summary Documents (SSD) | TigZig MFPRO bulk Parquet (`api.tigzig.com/mf/v1/download/scheme_details_latest.parquet`) | Open compilation of public AMFI filings (CC0) with attribution to AMFI & TigZig | 2026-12-27 |
| `nav_history_panel.parquet` | AMFI India historical daily NAV archive | DuckDB HTTP range query on TigZig MFPRO `amfi_nav_master.parquet` | Open compilation of public AMFI filings (CC0) with attribution to AMFI & TigZig | 2026-12-27 |
| `aum_monthly_history.parquet` | AMFI India daily fund-level AUM filings | DuckDB HTTP range query on TigZig MFPRO `fund_aum_daily.parquet` | Open compilation of public AMFI filings (CC0) with attribution to AMFI & TigZig | 2026-12-27 |
| `amfi_nav_all_latest.txt` | AMFI India (`https://www.amfiindia.com/spages/NAVAll.txt`) | Semicolon-delimited official text snapshot | Public AMFI disclosure | 2026-12-27 |
| `ter_tracker_amfi.csv` | AMFI India daily TER disclosures | `captn3m0/india-mutual-fund-ter-tracker` (`data.csv`) | MIT License | 2026-12-27 |
| `india_short_term_rate_fred.csv` | OECD via FRED (`IRSTCI01INM156N`) | FRED CSV endpoint | Public statistical data with OECD/FRED citation | 2026-12-27 |
| `india_10y_gsec_fred.csv` | OECD via FRED (`INDIRLTLT01STM`) | FRED CSV endpoint | Public statistical data with OECD/FRED citation | 2026-12-27 |
| `rbi_policy_rates.csv`, `cpi_inflation.csv` | Reserve Bank of India (RBI) / MoSPI compiled | `aswinv90/indian-market-historical-data` | Non-Commercial Educational Research License (personal/educational use with attribution) | 2026-12-27 |
| `indices/*.parquet` | NSE Indices & BSE historical price-return series | `aswinv90/indian-market-historical-data` | Non-Commercial Educational Research License (not for commercial redistribution; official commercial TRI feeds require NSE Indices licensing) | 2026-12-27 |

**Important Licensing Note:** NSE Indices price-return series included here are strictly for non-commercial, personal, and educational research with attribution to the upstream compiler (`aswinv90/indian-market-historical-data`, Copyright (c) 2026 Aswin V). Official NSE Indices Total Return Index (TRI) bulk downloads are restricted by anti-bot controls and commercial licensing terms; therefore, equity benchmark-relative metrics use real Direct-Plan Growth Index Funds as transparent investable total-return proxies.

---

## Cleaned Dataset Schemas (`data/cleaned/`)

### 1. `schemes_master.parquet` / `schemes_master.csv`
Full universe of standard Indian mutual fund schemes (`source == 'MF'`; 163 Specialized Investment Funds excluded). Retains both active and inactive schemes for survivorship-bias diagnostics.

| Column | Type | Unit / Values | Description |
| --- | --- | --- | --- |
| `scheme_code` | int64 | Identifier | Unique AMFI scheme code |
| `isin` | string | Identifier | Primary ISIN (Growth or Payout) |
| `amfi_ssd_fund_id` | string | Identifier | AMFI Scheme Summary Document fund-family ID (shared across Direct/Regular/IDCW variants) |
| `scheme_name` | string | Text | Full AMFI scheme name |
| `fund_name_clean` | string | Text | Standardized parent fund name |
| `amc` | string | Text | Asset Management Company (66 unique AMCs) |
| `category_group` | string | Equity / Debt / Hybrid / Other | Broad asset-class group |
| `category_std` | string | Text | Standardized SEBI subcategory (harmonizing renamed labels such as `ELSS- Tax Saver Fund` -> `ELSS`) |
| `category_sub_raw` | string | Text | Original unharmonized subcategory string |
| `management_style` | string | Active / Passive | Passive if Index Fund or ETF |
| `is_passive` | bool | True / False | Boolean flag for passive schemes |
| `scheme_plan` | string | Direct / Regular / Other | Plan variant |
| `option_std` | string | Growth / IDCW / Bonus / Other | Distribution option (cross-checked against live AMFI `NAVAll.txt`) |
| `is_active` | bool | True / False | Whether the scheme is currently active |
| `fund_dedup_flag` | bool | True / False | **Critical:** `True` for exactly one row per fund family (`amfi_ssd_fund_id`). Always filter `fund_dedup_flag = TRUE` before summing AUM to prevent double-counting. |
| `allotment_date` | date | YYYY-MM-DD | Scheme inception/allotment date from SEBI SSD |
| `fund_age_years` | float | Years | Age relative to `2026-12-24` |
| `aum_cr_all_plans` | float | INR Crore | Combined fund-level AUM across all plans/options (as of `aum_date`) |
| `aum_date` | date | YYYY-MM-DD | Filing date of AUM snapshot |
| `ter_applicable` | float | % per annum | Plan-matched Total Expense Ratio (`ter_direct` for Direct, `ter_regular` for Regular) |
| `ber_applicable` | float | % per annum | Plan-matched Base Expense Ratio |
| `ter_direct` / `ter_regular` | float | % per annum | Direct / Regular plan Total Expense Ratio |
| `ter_ber_direct` / `ter_ber_regular` | float | % per annum | Direct / Regular plan Base Expense Ratio |
| `ter_date` | date | YYYY-MM-DD | Filing date of TER snapshot |
| `riskometer` | string | Low to Very High | Current AMFI/SEBI riskometer rating |
| `benchmark_filed` | string | Text | Official Tier-1 benchmark declared by the AMC |
| `benchmark_proxy_id` | string | Identifier | Mapped Direct Index Fund TR Proxy ID for benchmark-relative metrics |
| `benchmark_pri_id` | string | Identifier | Mapped NSE Price Return Index ID |
| `min_sip_inr` | float | INR | Parsed minimum monthly SIP amount from SSD text (where unambiguously stated) |
| `min_lumpsum_inr` | float | INR | Parsed minimum initial lump-sum application amount |
| `exit_load` | string | Text | Raw exit-load disclosure text |
| `fund_managers` | string | Text | Declared fund manager(s) |
| `potential_risk_class` | string | Text | SEBI Debt PRC matrix code (where applicable) |
| `amfi_nav_latest` | float | INR | Latest NAV from live AMFI `NAVAll.txt` cross-check |
| `amfi_nav_date` | date | YYYY-MM-DD | Date of live `NAVAll.txt` snapshot |

### 2. `panel_schemes.parquet` / `panel_schemes.csv`
Stratified analytical panel of 811 Growth schemes across 25 core SEBI categories and 40 AMCs (matched Direct + Regular pairs sampled across AUM quartiles, including 48 inactive/merged schemes and 7 Direct Index Fund TR proxies). Adds:
- `is_tr_proxy` (bool): `True` for the 7 benchmark tracking proxy funds.
- `tr_proxy_id` (string): Proxy identifier (e.g., `NIFTY_50_TR_PROXY`).

### 3. `nav_daily.parquet`
1,762,160 daily AMFI NAV observations (`2016-12-23` to `2026-12-24`).

| Column | Type | Description |
| --- | --- | --- |
| `scheme_code` | int64 | AMFI scheme code |
| `nav_date` | date | Observed NAV date (no forward filling across holidays/gaps) |
| `nav` | float64 | Return-continuous NAV (INR), back-adjusted only for confirmed 1:100 / 100:1 face-value splits/consolidations |
| `nav_raw` | float64 | Original unadjusted AMFI-published NAV (INR) |
| `is_extreme_move` | bool | Flag for single-day raw NAV move > 25% (6 events across 3 Liquid/Overnight fund pairs) |
| `is_fv_adjusted` | bool | `True` for the 6 Liquid/Overnight schemes whose pre-split/consolidation NAVs were back-adjusted |

### 4. `aum_monthly.parquet`
116,630 month-end fund-level AUM records (`2019-02-27` to `2026-12-23`) across 2,268 unique AMFI fund families (`aum_cr` in INR Crore).

### 5. `benchmarks_daily.parquet`
17 daily benchmark series (39,185 rows):
- `price_return_index`: `NIFTY_50`, `NIFTY_100`, `NIFTY_200`, `NIFTY_500`, `NIFTY_MIDCAP_50`, `NIFTY_BANK`, `NIFTY_IT`, `NIFTY_PHARMA`, `SENSEX`
- `volatility_index`: `INDIA_VIX`
- `direct_index_fund_tr_proxy`: `NIFTY_50_TR_PROXY` (120716), `NIFTY_NEXT_50_TR_PROXY` (120684), `NIFTY_100_TR_PROXY` (147666), `NIFTY_500_TR_PROXY` (147625), `NIFTY_MIDCAP_150_TR_PROXY` (147622), `NIFTY_SMALLCAP_250_TR_PROXY` (147623), `SENSEX_TR_PROXY` (118791)

### 6. `risk_free_monthly.parquet`
121 monthly observations (`2016-12-01` to `2026-12-01`):
- `rf_short_term_pct`: OECD/FRED India short-term interbank/call money rate (% p.a., `IRSTCI01INM156N`), used as the time-varying risk-free rate proxy
- `gsec_10y_pct`: OECD/FRED India 10-year government bond yield (% p.a., `INDIRLTLT01STM`)
- `rbi_repo_pct`: RBI Repo Rate (% p.a., as-of month start)
- `cpi_yoy_pct`: India CPI inflation YoY (% where available)

### 7. `scheme_metrics.parquet` / `scheme_scores.parquet`
Derived per-scheme financial performance, risk, drawdown, benchmark-relative, tail-risk, rolling-return consistency, and category-relative composite percentile scores. See [METHODOLOGY.md](METHODOLOGY.md) for exact formulas and conventions.

---

## Known Data Limitations

1. **No official NSE TRI bulk CSV:** Programmatic downloads from `niftyindices.com` are restricted by WAF/anti-bot controls and commercial licensing. Direct-Plan Growth Index Funds are used as transparent total-return proxies; they trail gross TRI slightly by their ultra-low TER (~0.21%–0.45% p.a.) and minor tracking error.
2. **Risk-free rate proxy:** Monthly OECD/FRED India short-term interbank/call money rate (`IRSTCI01INM156N`, 10-year mean 5.81%) is used rather than weekly RBI 91-day T-bill auction cut-off yields, which lack a stable open bulk API. Both track closely across Indian monetary cycles.
3. **AUM history start date:** Daily AMFI fund-level AUM begins `2019-02-11` (earlier fund sizes are unavailable from this public feed).
4. **Scheme-level (not plan-level) AUM:** AMFI daily disclosures report combined AUM across Direct, Regular, and IDCW plans per fund family.
5. **Minimum SIP parsing:** Free-text SEBI SSD descriptions vary across AMCs; `min_sip_inr` is parsed cleanly for ~38% of schemes without guessing ambiguous strings.
6. **Residual survivorship bias in long-horizon metrics:** Although 2,590 inactive schemes remain in `schemes_master` and 48 inactive schemes are included in the historical panel, schemes merged or wound up prior to 2016 or lacking AMFI digital archives remain unobserved.
7. **Historical TER snapshot:** Cross-sectional TER regressions use the current `2026-12` TER filing as an explanatory variable; investors should treat TER-vs-historical-return relationships as observational associations rather than strict causal effects (current TER can drift modestly over time due to AUM slab changes).
