# Data Dictionary

All datasets come from real, verifiable Indian financial disclosures and public statistical series. No synthetic or fabricated market observations are used.

**Observation Window:**
- Full scheme universe snapshot: `2026-12-23` to `2026-12-24` (AMFI daily filings & live `NAVAll.txt`)
- Historical daily NAV panel: `2016-12-23` to `2026-12-24` (10 full calendar years)
- Historical month-end AUM panel: `2019-02-27` to `2026-12-23`
- Risk-free rate & macro series: `2016-12` to `2026-12` (121 monthly observations)

---

## Sources, Licensing, and Redistribution Status

| Dataset | Upstream Origin | License / Terms | In GitHub Repo? | Download Date |
| --- | --- | --- | --- | --- |
| `scheme_details_latest.parquet` | AMFI India & SEBI Scheme Summary Documents (SSD) via TigZig MFPRO | CC0 (open compilation of public AMFI filings; attribution to AMFI & TigZig) | Yes | 2026-12-27 |
| `nav_history_panel.parquet` | AMFI India historical NAV archive via TigZig MFPRO `amfi_nav_master.parquet` | CC0 (attribution to AMFI & TigZig) | Yes | 2026-12-27 |
| `aum_monthly_history.parquet` | AMFI India daily AUM filings via TigZig MFPRO `fund_aum_daily.parquet` | CC0 (attribution to AMFI & TigZig) | Yes | 2026-12-27 |
| `amfi_nav_all_latest.txt` | AMFI India (`https://www.amfiindia.com/spages/NAVAll.txt`) | Public AMFI disclosure | Yes | 2026-12-27 |
| `ter_tracker_amfi.csv` | `captn3m0/india-mutual-fund-ter-tracker` | MIT License | Yes | 2026-12-27 |
| `india_short_term_rate_fred.csv` | OECD via FRED (`IRSTCI01INM156N`) | CC BY 4.0 (OECD Open Access; cite OECD/FRED) | Yes | 2026-12-27 |
| `india_10y_gsec_fred.csv` | OECD via FRED (`INDIRLTLT01STM`) | CC BY 4.0 (OECD Open Access; cite OECD/FRED) | Yes | 2026-12-27 |
| `rbi_policy_rates.csv`, `cpi_inflation.csv` | `aswinv90/indian-market-historical-data` | Non-Commercial Research License (no explicit redistribution clause) | No (gitignored) | 2026-12-27 |
| `indices/*.parquet` (10 NSE/BSE indices) | `aswinv90/indian-market-historical-data` | Non-Commercial Research License; underlying index data is proprietary to NSE Indices / Asia Index | No (gitignored) | 2026-12-27 |

### Reproducible Download Instructions for Restricted Datasets

To avoid redistributing files licensed strictly for personal/non-commercial research, `data/raw/indices/`, `data/raw/rbi_policy_rates.csv`, `data/raw/cpi_inflation.csv`, and their local-only derived Parquets (`data/cleaned/benchmarks_pri_local.parquet`, `data/cleaned/macro_restricted_local.parquet`) are excluded via `.gitignore`.

For personal, non-commercial, educational research, run:

```bash
python prepare_data.py
```

The script automatically downloads those files from `https://raw.githubusercontent.com/aswinv90/indian-market-historical-data/main/data/` (subject to Copyright (c) 2026 Aswin V non-commercial license and upstream exchange terms) and builds the local-only Parquet files. The core dashboard (`streamlit run app.py`) and all permitted equity benchmarks work out of the box without them.

---

## Cleaned Dataset Schemas (`data/cleaned/`)

All cleaned datasets are stored as ZSTD-compressed Parquet files (redundant CSV exports removed).

### 1. `schemes_master.parquet`
Full universe of standard Indian mutual fund schemes (`source == 'MF'`; 163 Specialized Investment Funds excluded). Retains both active and inactive schemes for survivorship-bias diagnostics.

| Column | Type | Unit / Values | Description |
| --- | --- | --- | --- |
| `scheme_code` | int64 | Identifier | Unique AMFI scheme code |
| `isin` | string | Identifier | Primary ISIN (Growth or Payout) |
| `amfi_ssd_fund_id` | string | Identifier | AMFI SSD fund-family ID shared across Direct/Regular/IDCW variants |
| `scheme_name` | string | Text | Full AMFI scheme name |
| `fund_name_clean` | string | Text | Standardized parent fund name |
| `amc` | string | Text | Asset Management Company (66 unique AMCs) |
| `category_group` | string | Equity / Debt / Hybrid / Other | Broad asset-class group |
| `category_std` | string | Text | Standardized SEBI subcategory (harmonizing renamed labels) |
| `category_sub_raw` | string | Text | Original unharmonized subcategory string |
| `management_style` | string | Active / Passive | Passive if Index Fund or ETF |
| `is_passive` | bool | True / False | Boolean flag for passive schemes |
| `scheme_plan` | string | Direct / Regular / Other | Plan variant |
| `option_std` | string | Growth / IDCW / Bonus / Other | Distribution option (explicit name keywords take priority over `NAVAll.txt` labels) |
| `is_active` | bool | True / False | Active status |
| `fund_dedup_flag` | bool | True / False | **True for one row per fund family.** Always filter `fund_dedup_flag = TRUE` before summing AUM. |
| `allotment_date` | date | YYYY-MM-DD | Scheme allotment/inception date |
| `fund_age_years` | float | Years | Age relative to `2026-12-24` |
| `aum_cr_all_plans` | float | INR Crore | Combined fund-level AUM across all plans/options |
| `aum_date` | date | YYYY-MM-DD | AUM filing date |
| `ter_applicable` / `ber_applicable` | float | % p.a. | Plan-matched TER / BER |
| `ter_direct` / `ter_regular` | float | % p.a. | Direct / Regular plan Total Expense Ratio |
| `ter_ber_direct` / `ter_ber_regular` | float | % p.a. | Direct / Regular plan Base Expense Ratio |
| `ter_date` | date | YYYY-MM-DD | TER filing date |
| `riskometer` | string | Low to Very High | Current AMFI/SEBI riskometer rating |
| `benchmark_filed` | string | Text | Official Tier-1 benchmark declared by the AMC |
| `benchmark_proxy_id` | string | Identifier | Mapped Direct Index Fund TR Proxy ID |
| `benchmark_pri_id` | string | Identifier | Mapped NSE Price Return Index ID |
| `min_sip_inr` / `min_lumpsum_inr` | float | INR | Parsed minimum SIP / initial lump-sum amount |
| `exit_load`, `fund_managers`, `potential_risk_class` | string | Text | Disclosure metadata |
| `amfi_nav_latest`, `amfi_nav_date` | float / date | INR / Date | Live AMFI `NAVAll.txt` cross-check |

### 2. `panel_schemes.parquet`
Stratified analytical panel of 811 pure Growth schemes across 25 core SEBI categories and 40 AMCs (matched Direct + Regular pairs, 48 inactive/merged schemes, and 7 Direct Index Fund TR proxies). Adds `is_tr_proxy` and `tr_proxy_id`.

### 3. `nav_daily.parquet`
1,762,160 daily AMFI NAV observations (`2016-12-23` to `2026-12-24`): `scheme_code`, `nav_date`, `nav` (return-continuous, back-adjusted only for 6 confirmed 1:100 / 100:1 face-value splits/consolidations), `nav_raw`, `is_extreme_move`, `is_fv_adjusted`.

### 4. `aum_monthly.parquet`
116,630 month-end fund-level AUM records (`2019-02-27` to `2026-12-23`) across 2,268 unique AMFI fund families (`aum_cr` in INR Crore).

### 5. `benchmarks_daily.parquet` (Permitted — Included in GitHub)
7 Direct-Plan Growth Index Fund Total-Return Proxies derived from public AMFI NAVs: `NIFTY_50_TR_PROXY` (120716), `NIFTY_NEXT_50_TR_PROXY` (120684), `NIFTY_100_TR_PROXY` (147666), `NIFTY_500_TR_PROXY` (147625), `NIFTY_MIDCAP_150_TR_PROXY` (147622), `NIFTY_SMALLCAP_250_TR_PROXY` (147623), `SENSEX_TR_PROXY` (118791).

### 6. `risk_free_monthly.parquet` (Permitted — Included in GitHub)
121 monthly observations (`2016-12-01` to `2026-12-01`) of OECD/FRED series (CC BY 4.0):
- `rf_short_term_pct`: India short-term interbank/call money rate (% p.a., `IRSTCI01INM156N`)
- `gsec_10y_pct`: India 10-year government bond yield (% p.a., `INDIRLTLT01STM`)

### 7. Local-Only Restricted Files (Gitignored, Generated by `prepare_data.py`)
- `benchmarks_pri_local.parquet`: 10 NSE/BSE price-return and volatility indices (`NIFTY_50`, `NIFTY_100`, `NIFTY_200`, `NIFTY_500`, `NIFTY_MIDCAP_50`, `NIFTY_BANK`, `NIFTY_IT`, `NIFTY_PHARMA`, `SENSEX`, `INDIA_VIX`).
- `macro_restricted_local.parquet`: `rbi_repo_pct` (RBI Repo Rate %) and `cpi_yoy_pct` (explicitly mapped from `Inflation_YoY_Pct`, India CPI YoY % inflation through March 2025).

### 8. `scheme_metrics.parquet` and `scheme_scores.parquet`
Derived per-scheme financial performance, risk, drawdown, benchmark-relative, tail-risk, rolling consistency, and category-relative composite percentile scores — regenerated automatically by `python prepare_data.py`.

---

## Known Data Limitations

1. **No official NSE TRI bulk CSV:** Programmatic downloads from `niftyindices.com` are restricted by anti-bot controls and commercial licensing. Direct-Plan Growth Index Funds serve as investable total-return proxies (trailing gross TRI slightly by ~0.21%–0.45% p.a. TER).
2. **Risk-free rate proxy:** Monthly OECD/FRED short-term interbank/call money rate (`IRSTCI01INM156N`, 10-year mean 5.81%) proxies RBI 91-day T-bill auction cut-off yields.
3. **AUM history start date:** Daily AMFI fund-level AUM begins `2019-02-11`.
4. **Scheme-level AUM:** Reported combined across Direct, Regular, and IDCW plans per fund family.
5. **CPI series coverage:** Upstream `cpi_inflation.csv` (`Inflation_YoY_Pct`) ends in March 2025.
6. **Residual survivorship bias:** Pre-2016 scheme closures lacking AMFI digital archives remain unobserved.
7. **Historical TER snapshot:** Cross-sectional TER regressions use the `2026-12` TER filing rather than longitudinal TER histories.
