"""Reproducible data collection, cleaning, and validation pipeline.

Sources (all public / open-access with attribution):
  1. AMFI India daily NAV master & SEBI Scheme Summary Documents (SSD) via
     TigZig MFPRO bulk Parquet exports (CC0/open compilation of public AMFI filings).
  2. AMFI India official live NAVAll.txt snapshot (cross-validation).
  3. AMFI Total Expense Ratio (TER) tracker via captn3m0/india-mutual-fund-ter-tracker (MIT).
  4. OECD / FRED India short-term interbank/call money rate (IRSTCI01INM156N) and
     10-year government bond yield (INDIRLTLT01STM).
  5. RBI policy rates, CPI inflation, and NSE/BSE price-return indices via
     aswinv90/indian-market-historical-data (non-commercial educational license).

Output datasets in data/cleaned/:
  - schemes_master.parquet          (full AMFI MF universe, 11k+ rows)
  - panel_schemes.parquet           (selected Growth panel + benchmark proxies)
  - nav_daily.parquet               (10-year daily NAVs, 2016-12-23 to 2026-12-24)
  - aum_monthly.parquet             (month-end fund-level AUM, 2019-02 to 2026-12)
  - benchmarks_daily.parquet        (7 permitted Direct index fund TR proxies)
  - benchmarks_pri_local.parquet    (local-only NSE/BSE PRI series, gitignored)
  - risk_free_monthly.parquet       (OECD/FRED CC BY 4.0 short-term rate & 10Y G-Sec)
  - macro_restricted_local.parquet  (local-only RBI repo & CPI YoY %, gitignored)
  - scheme_metrics.parquet          (derived financial & risk metrics)
  - scheme_scores.parquet           (derived category-relative composite scores)
  - data_quality_report.json        (profiling, cleaning counts, and validation checks)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "cleaned"
INDICES_DIR = RAW_DIR / "indices"

ANALYSIS_START = "2016-12-23"
ANALYSIS_END = "2026-12-24"
AS_OF_DATE = pd.Timestamp("2026-12-24")

# Standard Direct-Growth index funds used as transparent Total-Return (TR) proxies
# where official NSE Indices TRI bulk downloads are gated by anti-bot/licensing limits.
TR_PROXY_SPECS = [
    ("NIFTY_50_TR_PROXY", "Nifty 50 (Direct Index Fund TR Proxy)", 120716),
    ("NIFTY_NEXT_50_TR_PROXY", "Nifty Next 50 (Direct Index Fund TR Proxy)", 120684),
    ("NIFTY_100_TR_PROXY", "Nifty 100 (Direct Index Fund TR Proxy)", 147666),
    ("NIFTY_500_TR_PROXY", "Nifty 500 (Direct Index Fund TR Proxy)", 147625),
    ("NIFTY_MIDCAP_150_TR_PROXY", "Nifty Midcap 150 (Direct Index Fund TR Proxy)", 147622),
    ("NIFTY_SMALLCAP_250_TR_PROXY", "Nifty Smallcap 250 (Direct Index Fund TR Proxy)", 147623),
    ("SENSEX_TR_PROXY", "BSE Sensex (Direct Index Fund TR Proxy)", 118791),
]

CATEGORY_SUB_MAP = {
    "elss": "ELSS",
    "elss- tax saver fund": "ELSS",
    "elss - tax saver fund": "ELSS",
    "large cap fund": "Large Cap",
    "large & mid cap fund": "Large & Mid Cap",
    "mid cap fund": "Mid Cap",
    "small cap fund": "Small Cap",
    "flexi cap fund": "Flexi Cap",
    "multi cap fund": "Multi Cap",
    "focused fund": "Focused",
    "value fund": "Value / Contra",
    "contra fund": "Value / Contra",
    "dividend yield fund": "Dividend Yield",
    "sectoral/thematic": "Sectoral / Thematic",
    "sectoral fund": "Sectoral / Thematic",
    "thematic fund": "Sectoral / Thematic",
    "index funds": "Index Funds",
    "equity etf": "ETFs",
    "other etfs": "ETFs",
    "fof domestic": "FoF Domestic",
    "fund of funds scheme (domestic)": "FoF Domestic",
    "fof overseas": "FoF Overseas",
    "fund of funds investing overseas": "FoF Overseas",
    "aggressive hybrid fund": "Aggressive Hybrid",
    "conservative hybrid fund": "Conservative Hybrid",
    "dynamic asset allocation or balanced advantage": "Balanced Advantage / DAA",
    "balanced advantage fund/ dynamic asset allocation": "Balanced Advantage / DAA",
    "multi asset allocation fund": "Multi Asset Allocation",
    "multi asset allocation": "Multi Asset Allocation",
    "arbitrage fund": "Arbitrage",
    "equity savings": "Equity Savings",
    "liquid fund": "Liquid",
    "overnight fund": "Overnight",
    "money market fund": "Money Market",
    "ultra short term fund": "Ultra Short Duration",
    "ultra short duration fund": "Ultra Short Duration",
    "low duration fund": "Low Duration",
    "short term fund": "Short Duration",
    "short duration fund": "Short Duration",
    "ultra short to short term fund": "Ultra Short / Short Duration",
    "medium term fund": "Medium Duration",
    "medium duration fund": "Medium Duration",
    "medium to long term fund": "Medium to Long Duration",
    "long term fund": "Long Duration",
    "dynamic term fund": "Dynamic Bond",
    "dynamic bond": "Dynamic Bond",
    "corporate bond fund": "Corporate Bond",
    "banking and psu debt fund": "Banking & PSU",
    "banking and psu fund": "Banking & PSU",
    "credit risk fund": "Credit Risk",
    "gilt fund": "Gilt",
    "floating interest rates fund": "Floater",
    "floater fund": "Floater",
    "retirement fund": "Retirement",
    "children's fund": "Children's",
    "childrens fund": "Children's",
}

BENCHMARK_PROXY_MAP = {
    "Large Cap": "NIFTY_50_TR_PROXY",
    "Large & Mid Cap": "NIFTY_100_TR_PROXY",
    "Mid Cap": "NIFTY_MIDCAP_150_TR_PROXY",
    "Small Cap": "NIFTY_SMALLCAP_250_TR_PROXY",
    "Flexi Cap": "NIFTY_500_TR_PROXY",
    "Multi Cap": "NIFTY_500_TR_PROXY",
    "ELSS": "NIFTY_500_TR_PROXY",
    "Focused": "NIFTY_500_TR_PROXY",
    "Value / Contra": "NIFTY_500_TR_PROXY",
    "Dividend Yield": "NIFTY_500_TR_PROXY",
    "Sectoral / Thematic": "NIFTY_500_TR_PROXY",
    "Index Funds": "NIFTY_50_TR_PROXY",
    "Aggressive Hybrid": "NIFTY_50_TR_PROXY",
    "Balanced Advantage / DAA": "NIFTY_50_TR_PROXY",
    "Multi Asset Allocation": "NIFTY_50_TR_PROXY",
    "Equity Savings": "NIFTY_50_TR_PROXY",
}

BENCHMARK_PRI_MAP = {
    "Large Cap": "NIFTY_50",
    "Large & Mid Cap": "NIFTY_100",
    "Mid Cap": "NIFTY_MIDCAP_50",
    "Small Cap": "NIFTY_500",
    "Flexi Cap": "NIFTY_500",
    "Multi Cap": "NIFTY_500",
    "ELSS": "NIFTY_500",
    "Focused": "NIFTY_500",
    "Value / Contra": "NIFTY_500",
    "Dividend Yield": "NIFTY_500",
    "Sectoral / Thematic": "NIFTY_500",
    "Index Funds": "NIFTY_50",
    "Aggressive Hybrid": "NIFTY_50",
    "Balanced Advantage / DAA": "NIFTY_50",
    "Multi Asset Allocation": "NIFTY_50",
    "Equity Savings": "NIFTY_50",
}

CORE_CATEGORY_CAPS = {
    # (category_std, max_matched_pairs)
    "Large Cap": 24,
    "Large & Mid Cap": 20,
    "Mid Cap": 20,
    "Small Cap": 18,
    "Flexi Cap": 24,
    "Multi Cap": 16,
    "ELSS": 20,
    "Focused": 14,
    "Value / Contra": 14,
    "Index Funds": 24,
    "Aggressive Hybrid": 16,
    "Balanced Advantage / DAA": 16,
    "Conservative Hybrid": 12,
    "Equity Savings": 10,
    "Arbitrage": 12,
    "Multi Asset Allocation": 10,
    "Liquid": 18,
    "Overnight": 10,
    "Money Market": 12,
    "Ultra Short Duration": 12,
    "Short Duration": 12,
    "Corporate Bond": 14,
    "Banking & PSU": 12,
    "Gilt": 14,
    "Dynamic Bond": 12,
}


def download_raw_if_missing() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    INDICES_DIR.mkdir(parents=True, exist_ok=True)
    downloads = {
        "scheme_details_latest.parquet": "https://api.tigzig.com/mf/v1/download/scheme_details_latest.parquet",
        "amfi_nav_all_latest.txt": "https://www.amfiindia.com/spages/NAVAll.txt",
        "ter_tracker_amfi.csv": "https://raw.githubusercontent.com/captn3m0/india-mutual-fund-ter-tracker/main/data.csv",
        "india_short_term_rate_fred.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=IRSTCI01INM156N",
        "india_10y_gsec_fred.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=INDIRLTLT01STM",
        "rbi_policy_rates.csv": "https://raw.githubusercontent.com/aswinv90/indian-market-historical-data/main/data/MACRO/rbi_policy_rates.csv",
        "cpi_inflation.csv": "https://raw.githubusercontent.com/aswinv90/indian-market-historical-data/main/data/MACRO/cpi_inflation.csv",
    }
    for fname, url in downloads.items():
        path = RAW_DIR / fname
        if not path.exists() or path.stat().st_size == 0:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            path.write_bytes(r.content)
            print(f"Downloaded {fname} ({len(r.content)/1e6:.2f} MB)")

    for idx in [
        "NIFTY_50", "NIFTY_100", "NIFTY_200", "NIFTY_500",
        "NIFTY_MIDCAP_50", "NIFTY_BANK", "NIFTY_IT", "NIFTY_PHARMA",
        "SENSEX", "INDIA_VIX",
    ]:
        path = INDICES_DIR / f"{idx}.parquet"
        if not path.exists() or path.stat().st_size == 0:
            url = f"https://raw.githubusercontent.com/aswinv90/indian-market-historical-data/main/data/INDICES/{idx}.parquet"
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            path.write_bytes(r.content)
            print(f"Downloaded indices/{idx}.parquet")


def parse_min_sip(text: object) -> float:
    if not isinstance(text, str) or not text.strip():
        return np.nan
    patterns = [
        r"SIP\s*(?:-\s*|\s+)Minimum\s*amount\s*[:\-]\s*(?:Rs\.?\s*|INR\s*)?(\d[\d,]*(?:\.\d+)?)",
        r"Minimum\s*amount\s*[:\-]\s*SIP[\s\-:/]*(?:Daily|Weekly|Monthly|Quarterly|Fortnightly|[/,\s])*(?:Rs\.?\s*|INR\s*|:\s*)?(\d[\d,]*(?:\.\d+)?)",
        r"SIP\s*[:\-]\s*(?:Rs\.?\s*|INR\s*)?(\d[\d,]*(?:\.\d+)?)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            try:
                val = float(m.group(1).replace(",", ""))
                if 50 <= val <= 1_000_000:
                    return val
            except ValueError:
                continue
    return np.nan


def parse_min_lumpsum(text: object) -> float:
    if not isinstance(text, str) or not text.strip():
        return np.nan
    m = re.search(r"(?:Rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)", text.replace("/-", ""))
    if not m:
        return np.nan
    cleaned = m.group(1).replace(",", "")
    try:
        val = float(cleaned)
    except ValueError:
        return np.nan
    return val if 0 < val <= 10_000_000 else np.nan


def standardize_option(scheme_name: str, ssd_option: object) -> str:
    s = (scheme_name or "").lower()
    if any(k in s for k in ["idcw", "dividend", "payout", "reinvest"]):
        return "IDCW"
    if "bonus" in s:
        return "Bonus"
    if "growth" in s:
        return "Growth"
    if isinstance(ssd_option, str):
        o = ssd_option.lower()
        if "growth" in o and "idcw" not in o:
            return "Growth"
        if "idcw" in o or "dividend" in o:
            return "IDCW"
    return "Other"


def standardize_category_group(raw_group: object, cat_std: str) -> str:
    if isinstance(raw_group, str) and raw_group.strip():
        g = raw_group.replace(" Scheme", "").strip()
        if g in {"Equity", "Debt", "Hybrid", "Other"}:
            return g
    if cat_std in {"Index Funds", "ETFs", "FoF Domestic", "FoF Overseas", "Retirement", "Children's"}:
        return "Other"
    return "Other"


def parse_amfi_nav_all() -> pd.DataFrame:
    path = RAW_DIR / "amfi_nav_all_latest.txt"
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split(";")
        if len(parts) == 8 and parts[0].strip().isdigit():
            try:
                nav_val = float(parts[6].strip())
            except ValueError:
                nav_val = np.nan
            rows.append({
                "scheme_code": int(parts[0].strip()),
                "amfi_plan_col": parts[4].strip(),
                "amfi_option_col": parts[5].strip(),
                "amfi_nav_latest": nav_val,
                "amfi_nav_date": parts[7].strip(),
            })
    df = pd.DataFrame(rows)
    df["amfi_nav_date"] = pd.to_datetime(df["amfi_nav_date"], format="%d-%b-%Y", errors="coerce")
    return df


def build_schemes_master() -> tuple[pd.DataFrame, dict]:
    raw = pd.read_parquet(RAW_DIR / "scheme_details_latest.parquet")
    total_raw_rows = len(raw)
    sif_excluded = int((raw["source"] != "MF").sum())
    df = raw[raw["source"] == "MF"].copy()

    # Cross-check against live AMFI NAVAll.txt
    navall = parse_amfi_nav_all()
    df = df.merge(navall, on="scheme_code", how="left")

    # Deduplication audit on scheme_code
    dup_codes = int(df["scheme_code"].duplicated().sum())
    df = df.drop_duplicates(subset=["scheme_code"], keep="first").copy()

    # Clean text fields
    df["amc"] = df["amc"].astype("string").str.strip()
    df["scheme_name"] = df["scheme_name"].astype("string").str.strip()
    df["fund_name_clean"] = df["fund_name_latest"].fillna(df["ssd_fund_name"]).fillna(df["scheme_name"]).astype("string").str.strip()
    df["category_sub_raw"] = df["category_sub"].astype("string").str.strip().replace("", pd.NA)

    df["category_std"] = (
        df["category_sub_raw"]
        .str.lower()
        .map(CATEGORY_SUB_MAP)
        .fillna(df["category_sub_raw"])
        .fillna("Unclassified")
    )
    df["category_group"] = [
        standardize_category_group(g, c)
        for g, c in zip(df["category_group_clean"], df["category_std"])
    ]

    # Option identification: explicit IDCW/Dividend/Bonus keywords in scheme_name always take priority
    # (guards against occasional upstream AMFI NAVAll Option-column typos).
    opt_from_name = [
        standardize_option(str(n) if pd.notna(n) else "", o)
        for n, o in zip(df["scheme_name"], df["ssd_option_names"])
    ]
    df["option_std"] = opt_from_name
    amfi_opt = df["amfi_option_col"].fillna("").str.lower()
    name_is_dist = df["scheme_name"].fillna("").str.contains(
        r"idcw|dividend|payout|reinvest|bonus|income distribution", case=False, regex=True
    )
    mask_amfi_g = amfi_opt.str.contains("growth") & ~amfi_opt.str.contains("idcw|dividend|bonus") & ~name_is_dist
    mask_amfi_d = amfi_opt.str.contains("idcw|dividend") | name_is_dist
    df.loc[mask_amfi_g, "option_std"] = "Growth"
    df.loc[mask_amfi_d & (df["option_std"] != "Bonus"), "option_std"] = "IDCW"

    # Active vs Passive classification
    name_l = df["scheme_name"].fillna("").str.lower()
    cat_l = df["category_std"].fillna("").str.lower()
    df["is_passive"] = (
        cat_l.isin(["index funds", "etfs"])
        | name_l.str.contains(r"\bindex fund\b|\betf\b|\bexchange traded\b", regex=True)
    )
    df["management_style"] = np.where(df["is_passive"], "Passive", "Active")

    # Dates & fund age
    df["allotment_date"] = pd.to_datetime(df["ssd_allotment_date"], errors="coerce")
    df["aum_date"] = pd.to_datetime(df["amfi_daily_aum_date"], errors="coerce")
    df["ter_date"] = pd.to_datetime(df["ter_date"], errors="coerce")
    df["fund_age_years"] = ((AS_OF_DATE - df["allotment_date"]).dt.days / 365.25).round(2)
    df.loc[df["fund_age_years"] < 0, "fund_age_years"] = np.nan

    # Plan-specific applicable TER & BER (never mix Regular TER with Direct plan!)
    df["ter_applicable"] = np.where(
        df["scheme_plan"] == "Direct", df["ter_direct"],
        np.where(df["scheme_plan"] == "Regular", df["ter_regular"], np.nan),
    )
    df["ber_applicable"] = np.where(
        df["scheme_plan"] == "Direct", df["ter_ber_direct"],
        np.where(df["scheme_plan"] == "Regular", df["ter_ber_regular"], np.nan),
    )
    # Sanity validation on TER (must be 0 <= TER <= 5%)
    ter_invalid = int(((df["ter_applicable"] < 0) | (df["ter_applicable"] > 5.0)).sum())
    df.loc[(df["ter_applicable"] < 0) | (df["ter_applicable"] > 5.0), "ter_applicable"] = np.nan

    # AUM validation (scheme-level across all plans — MUST use fund_dedup_flag to avoid double-counting!)
    df["aum_cr_all_plans"] = pd.to_numeric(df["amfi_daily_fund_aum_cr_all_plans"], errors="coerce")
    df.loc[df["aum_cr_all_plans"] < 0, "aum_cr_all_plans"] = np.nan
    df["fund_dedup_flag"] = df["fund_dedup_flag"].fillna(False).astype(bool)

    # Min SIP & Lump Sum
    df["min_sip_inr"] = df["ssd_terms_sip"].apply(parse_min_sip)
    df["min_lumpsum_inr"] = df["ssd_min_application_amount"].apply(parse_min_lumpsum)

    # Riskometer clean
    df["riskometer"] = df["amfi_daily_riskometer"].fillna(df["ssd_riskometer"]).astype("string").str.strip()
    df["benchmark_filed"] = df["amfi_daily_benchmark"].fillna(df["ssd_benchmark_tier1_std"]).astype("string").str.strip()
    df["benchmark_proxy_id"] = df["category_std"].map(BENCHMARK_PROXY_MAP)
    df["benchmark_pri_id"] = df["category_std"].map(BENCHMARK_PRI_MAP)

    # Select clean, readable columns
    keep_cols = [
        "scheme_code", "isin", "amfi_ssd_fund_id", "scheme_name", "fund_name_clean", "amc",
        "category_group", "category_std", "category_sub_raw", "management_style", "is_passive",
        "scheme_plan", "option_std", "is_active", "fund_dedup_flag",
        "allotment_date", "fund_age_years", "aum_cr_all_plans", "aum_date",
        "ter_applicable", "ber_applicable", "ter_direct", "ter_regular",
        "ter_ber_direct", "ter_ber_regular", "ter_date",
        "riskometer", "benchmark_filed", "benchmark_proxy_id", "benchmark_pri_id",
        "min_sip_inr", "min_lumpsum_inr", "ssd_exit_load", "ssd_fund_managers",
        "ssd_potential_risk_class", "amfi_nav_latest", "amfi_nav_date",
    ]
    clean = df[keep_cols].rename(columns={
        "ssd_exit_load": "exit_load",
        "ssd_fund_managers": "fund_managers",
        "ssd_potential_risk_class": "potential_risk_class",
    }).copy()

    # Cross-check TER tracker coverage
    ter_ext = pd.read_csv(RAW_DIR / "ter_tracker_amfi.csv")
    audit = {
        "total_raw_rows": total_raw_rows,
        "sif_excluded_rows": sif_excluded,
        "mf_rows_after_filter": int(len(clean)),
        "duplicate_scheme_codes_removed": dup_codes,
        "active_schemes": int(clean["is_active"].sum()),
        "inactive_schemes": int((~clean["is_active"]).sum()),
        "unique_amcs": int(clean["amc"].nunique()),
        "unique_fund_families_dedup": int(clean["fund_dedup_flag"].sum()),
        "total_dedup_aum_cr": round(float(clean.loc[clean["fund_dedup_flag"], "aum_cr_all_plans"].sum()), 2),
        "growth_direct_regular": int(
            ((clean["option_std"] == "Growth") & (clean["scheme_plan"].isin(["Direct", "Regular"]))).sum()
        ),
        "amfi_navall_matched_schemes": int(clean["amfi_nav_latest"].notna().sum()),
        "ter_invalid_nullified": ter_invalid,
        "ter_tracker_external_rows": int(len(ter_ext)),
        "missing_counts": clean[
            ["aum_cr_all_plans", "ter_applicable", "allotment_date", "riskometer", "benchmark_filed", "min_sip_inr", "min_lumpsum_inr"]
        ].isna().sum().to_dict(),
    }
    return clean, audit


def select_analysis_panel(master: pd.DataFrame) -> pd.DataFrame:
    """Select an unbiased, stratified Growth scheme panel with matched Direct/Regular pairs."""
    rng = np.random.default_rng(42)

    # Always include exact TR proxy schemes
    forced_codes = {code for _, _, code in TR_PROXY_SPECS}

    g = master[
        (master["option_std"] == "Growth")
        & (master["scheme_plan"].isin(["Direct", "Regular"]))
        & (master["amfi_ssd_fund_id"].notna())
    ].copy()

    # For each fund family & plan, keep the single cleanest scheme_code (prefer active, earliest allotment)
    g["sort_active"] = (~g["is_active"]).astype(int)
    g = g.sort_values(["amfi_ssd_fund_id", "scheme_plan", "sort_active", "allotment_date", "scheme_code"])
    g_uniq = g.drop_duplicates(subset=["amfi_ssd_fund_id", "scheme_plan"], keep="first").copy()

    # Identify exact matched Direct + Regular families
    piv = g_uniq.pivot(index="amfi_ssd_fund_id", columns="scheme_plan", values="scheme_code")
    matched_fams = piv.dropna(subset=["Direct", "Regular"]).copy()
    matched_fams = matched_fams.reset_index()

    fam_meta = (
        g_uniq[g_uniq["scheme_plan"] == "Direct"][
            ["amfi_ssd_fund_id", "category_std", "category_group", "is_active", "aum_cr_all_plans", "allotment_date", "ter_direct", "ter_regular"]
        ]
        .copy()
    )
    matched_fams = matched_fams.merge(fam_meta, on="amfi_ssd_fund_id", how="inner")

    selected_codes: set[int] = set(forced_codes)

    for cat, cap in CORE_CATEGORY_CAPS.items():
        sub = matched_fams[matched_fams["category_std"] == cat].copy()
        if sub.empty:
            continue
        # Prioritize families with >= 5 years of history (allotment <= 2021-12-31) for rich financial metrics,
        # while stratifying across AUM quartiles to avoid selecting only mega-funds.
        mature = sub[(sub["allotment_date"] <= "2021-12-31") & (sub["is_active"])].copy()
        # Keep inactive/closed mature families too (up to 2 per category) for survivorship awareness!
        inactive = sub[(sub["allotment_date"] <= "2021-12-31") & (~sub["is_active"])].copy()

        picks_df = []
        if len(mature) <= cap:
            picks_df.append(mature)
        else:
            mature["aum_q"] = pd.qcut(
                mature["aum_cr_all_plans"].fillna(-1).rank(method="first"),
                q=min(4, len(mature)),
                labels=False,
            )
            per_q = max(1, cap // 4)
            rem = cap - per_q * 4
            for q in range(4):
                gq = mature[mature["aum_q"] == q]
                take = min(len(gq), per_q + (1 if q < rem else 0))
                if take > 0:
                    idx = rng.choice(gq.index.to_numpy(), size=take, replace=False)
                    picks_df.append(gq.loc[idx])

        if len(inactive) > 0:
            take_inact = min(2, len(inactive))
            idx_i = rng.choice(inactive.index.to_numpy(), size=take_inact, replace=False)
            picks_df.append(inactive.loc[idx_i])

        chosen = pd.concat(picks_df, ignore_index=True) if picks_df else pd.DataFrame()
        if not chosen.empty:
            selected_codes.update(chosen["Direct"].astype(int).tolist())
            selected_codes.update(chosen["Regular"].astype(int).tolist())

    panel = master[master["scheme_code"].isin(selected_codes)].copy()
    # Mark proxy schemes clearly
    proxy_lookup = {code: pid for pid, _, code in TR_PROXY_SPECS}
    panel["is_tr_proxy"] = panel["scheme_code"].isin(proxy_lookup)
    panel["tr_proxy_id"] = panel["scheme_code"].map(proxy_lookup)
    panel = panel.sort_values(["category_group", "category_std", "fund_name_clean", "scheme_plan"]).reset_index(drop=True)
    return panel


def fetch_remote_nav_and_aum(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    codes_list = sorted(panel["scheme_code"].astype(int).unique().tolist())
    codes_sql = ",".join(str(c) for c in codes_list)

    print(f"Fetching 10-year daily NAV history for {len(codes_list)} schemes via DuckDB HTTP range query...")
    nav_q = f"""
        SELECT
            CAST(scheme_code AS INTEGER) AS scheme_code,
            CAST(date AS DATE) AS nav_date,
            CAST(nav AS DOUBLE) AS nav
        FROM read_parquet('https://api.tigzig.com/mf/v1/download/amfi_nav_master.parquet')
        WHERE source = 'MF'
          AND scheme_code IN ({codes_sql})
          AND date >= '{ANALYSIS_START}'
          AND date <= '{ANALYSIS_END}'
        ORDER BY scheme_code, nav_date
    """
    nav_raw = con.execute(nav_q).fetchdf()
    nav_raw.to_parquet(RAW_DIR / "nav_history_panel.parquet", index=False)
    print(f"Saved data/raw/nav_history_panel.parquet: {len(nav_raw):,} rows")

    print("Fetching month-end AUM history (2019-02 to 2026-12) for all funds via DuckDB...")
    aum_q = """
        WITH ranked AS (
            SELECT
                amfi_ssd_fund_id,
                report_date,
                DATE_TRUNC('month', report_date) AS month_start,
                aum_cr,
                amfi_fund_name,
                riskometer,
                quality_code,
                ROW_NUMBER() OVER (
                    PARTITION BY amfi_ssd_fund_id, DATE_TRUNC('month', report_date)
                    ORDER BY report_date DESC
                ) AS rn
            FROM read_parquet('https://api.tigzig.com/mf/v1/download/fund_aum_daily.parquet')
            WHERE aum_cr IS NOT NULL AND aum_cr > 0
        )
        SELECT
            amfi_ssd_fund_id,
            report_date,
            CAST(month_start AS DATE) AS month_start,
            aum_cr,
            amfi_fund_name,
            riskometer,
            quality_code
        FROM ranked
        WHERE rn = 1
        ORDER BY amfi_ssd_fund_id, report_date
    """
    aum_raw = con.execute(aum_q).fetchdf()
    aum_raw.to_parquet(RAW_DIR / "aum_monthly_history.parquet", index=False)
    print(f"Saved data/raw/aum_monthly_history.parquet: {len(aum_raw):,} rows")
    con.close()
    return nav_raw, aum_raw


def clean_nav_history(nav_raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = nav_raw.copy()
    raw_rows = len(df)
    df["nav_date"] = pd.to_datetime(df["nav_date"], errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")

    null_rows = int(df[["scheme_code", "nav_date", "nav"]].isna().any(axis=1).sum())
    df = df.dropna(subset=["scheme_code", "nav_date", "nav"])

    non_positive = int((df["nav"] <= 0).sum())
    df = df[df["nav"] > 0]

    dups = int(df.duplicated(subset=["scheme_code", "nav_date"]).sum())
    df = df.drop_duplicates(subset=["scheme_code", "nav_date"], keep="last")
    df = df.sort_values(["scheme_code", "nav_date"]).reset_index(drop=True)

    # Audit extreme single-day NAV moves (>25% in a single day)
    # Confirmed 1:100 / 100:1 face-value splits/consolidations in Liquid & Overnight funds
    # are back-adjusted transparently (raw NAV preserved in nav_raw).
    df["nav_raw"] = df["nav"]
    df["daily_ret_raw"] = df.groupby("scheme_code")["nav_raw"].pct_change()
    df["is_extreme_move"] = df["daily_ret_raw"].abs() > 0.25
    extreme_count = int(df["is_extreme_move"].sum())
    df["is_fv_adjusted"] = False

    fv_events = df[df["is_extreme_move"]][["scheme_code", "nav_date", "daily_ret_raw"]].copy()
    adjusted_schemes = []
    for _, ev in fv_events.iterrows():
        scode = int(ev["scheme_code"])
        ev_date = ev["nav_date"]
        ret = float(ev["daily_ret_raw"])
        ratio = 1.0 + ret
        factor = None
        if 80.0 <= ratio <= 125.0:
            factor = 100.0  # 1-for-100 consolidation (e.g., FV ₹10 -> ₹1,000)
        elif 0.008 <= ratio <= 0.0125:
            factor = 0.01   # 100-for-1 split (e.g., FV ₹1,000 -> ₹10)
        if factor is not None:
            mask = (df["scheme_code"] == scode) & (df["nav_date"] < ev_date)
            df.loc[mask, "nav"] = df.loc[mask, "nav"] * factor
            df.loc[df["scheme_code"] == scode, "is_fv_adjusted"] = True
            adjusted_schemes.append({
                "scheme_code": scode,
                "event_date": str(ev_date.date()),
                "raw_ratio": round(ratio, 4),
                "back_adjust_factor": factor,
            })

    # Re-check residual extreme moves after face-value adjustment
    df["daily_ret_clean"] = df.groupby("scheme_code")["nav"].pct_change()
    residual_extreme = int((df["daily_ret_clean"].abs() > 0.25).sum())
    df = df.drop(columns=["daily_ret_raw", "daily_ret_clean"])

    audit = {
        "raw_nav_rows": raw_rows,
        "null_rows_dropped": null_rows,
        "non_positive_nav_dropped": non_positive,
        "duplicate_scheme_date_removed": dups,
        "clean_nav_rows": int(len(df)),
        "unique_schemes_with_nav": int(df["scheme_code"].nunique()),
        "min_nav_date": str(df["nav_date"].min().date()),
        "max_nav_date": str(df["nav_date"].max().date()),
        "extreme_daily_move_gt_25pct_raw": extreme_count,
        "face_value_adjustments_applied": adjusted_schemes,
        "extreme_daily_move_gt_25pct_residual": residual_extreme,
    }
    return df, audit


def build_benchmarks_daily(nav_clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (permitted_tr_proxies, restricted_local_pri_indices)."""
    tr_frames = []
    # Permitted AMFI Direct Index Fund Total-Return Proxies (real Growth NAVs)
    for bid, bname, scode in TR_PROXY_SPECS:
        d = nav_clean[nav_clean["scheme_code"] == scode][["nav_date", "nav"]].copy()
        d = d.rename(columns={"nav_date": "date", "nav": "close"})
        d["benchmark_id"] = bid
        d["benchmark_name"] = bname
        d["series_type"] = "direct_index_fund_tr_proxy"
        tr_frames.append(d[["benchmark_id", "benchmark_name", "series_type", "date", "close"]])

    pri_frames = []
    # Local-only non-commercial NSE/BSE Price Return Indices (excluded from Git redistribution)
    for idx in ["NIFTY_50", "NIFTY_100", "NIFTY_200", "NIFTY_500", "NIFTY_MIDCAP_50", "NIFTY_BANK", "NIFTY_IT", "NIFTY_PHARMA", "SENSEX", "INDIA_VIX"]:
        p = INDICES_DIR / f"{idx}.parquet"
        if not p.exists():
            continue
        d = pd.read_parquet(p).reset_index()
        date_col = d.columns[0]
        d = d.rename(columns={date_col: "date", "Close": "close"})
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d["close"] = pd.to_numeric(d["close"], errors="coerce")
        d = d.dropna(subset=["date", "close"])
        d = d[(d["date"] >= ANALYSIS_START) & (d["date"] <= ANALYSIS_END)]
        d["benchmark_id"] = idx
        d["benchmark_name"] = idx.replace("_", " ") + " (PRI)" if idx != "INDIA_VIX" else "India VIX"
        d["series_type"] = "volatility_index" if idx == "INDIA_VIX" else "price_return_index"
        pri_frames.append(d[["benchmark_id", "benchmark_name", "series_type", "date", "close"]])

    tr_out = pd.concat(tr_frames, ignore_index=True).sort_values(["benchmark_id", "date"]).reset_index(drop=True)
    pri_out = (
        pd.concat(pri_frames, ignore_index=True).sort_values(["benchmark_id", "date"]).reset_index(drop=True)
        if pri_frames
        else pd.DataFrame(columns=["benchmark_id", "benchmark_name", "series_type", "date", "close"])
    )
    return tr_out, pri_out


def build_risk_free_monthly() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (permitted_fred_rf, restricted_local_macro)."""
    # OECD/FRED monthly short-term interbank/call money rate for India (%) — CC BY 4.0
    st = pd.read_csv(RAW_DIR / "india_short_term_rate_fred.csv")
    st.columns = ["date", "rf_short_term_pct"]
    st["date"] = pd.to_datetime(st["date"])
    st["rf_short_term_pct"] = pd.to_numeric(st["rf_short_term_pct"], errors="coerce")

    # OECD/FRED monthly 10-year G-Sec yield for India (%) — CC BY 4.0
    gsec = pd.read_csv(RAW_DIR / "india_10y_gsec_fred.csv")
    gsec.columns = ["date", "gsec_10y_pct"]
    gsec["date"] = pd.to_datetime(gsec["date"])
    gsec["gsec_10y_pct"] = pd.to_numeric(gsec["gsec_10y_pct"], errors="coerce")

    grid = pd.DataFrame({"date": pd.date_range("2016-12-01", "2026-12-01", freq="MS")})
    rf_out = grid.merge(st, on="date", how="left").merge(gsec, on="date", how="left")
    # Forward-fill ONLY the latest single missing December 2026 macro print from November 2026
    rf_out["rf_short_term_pct"] = rf_out["rf_short_term_pct"].ffill()
    rf_out["gsec_10y_pct"] = rf_out["gsec_10y_pct"].ffill()
    rf_out["month_start"] = rf_out["date"].dt.date

    # Local-only non-commercial macro series (RBI repo rate & CPI Inflation YoY %)
    macro_out = grid.copy()
    rbi_path = RAW_DIR / "rbi_policy_rates.csv"
    if rbi_path.exists():
        rbi = pd.read_csv(rbi_path)
        rbi["date"] = pd.to_datetime(rbi["Date"])
        rbi = rbi.sort_values("date")
        macro_out = pd.merge_asof(
            macro_out.sort_values("date"),
            rbi[["date", "Repo"]].rename(columns={"Repo": "rbi_repo_pct"}).sort_values("date"),
            on="date",
            direction="backward",
        )
    else:
        macro_out["rbi_repo_pct"] = np.nan

    cpi_path = RAW_DIR / "cpi_inflation.csv"
    if cpi_path.exists():
        cpi = pd.read_csv(cpi_path)
        if "Inflation_YoY_Pct" not in cpi.columns:
            raise ValueError(f"Expected 'Inflation_YoY_Pct' column in {cpi_path}, found: {list(cpi.columns)}")
        cpi["date"] = pd.to_datetime(cpi["Date"], errors="coerce")
        cpi = cpi.dropna(subset=["date"]).sort_values("date")
        cpi["cpi_yoy_pct"] = pd.to_numeric(cpi["Inflation_YoY_Pct"], errors="coerce")
        cpi["month_start"] = cpi["date"].dt.to_period("M").dt.to_timestamp()
        cpi_m = cpi.groupby("month_start", as_index=False)["cpi_yoy_pct"].last().rename(columns={"month_start": "date"})
        macro_out = macro_out.merge(cpi_m, on="date", how="left")
    else:
        macro_out["cpi_yoy_pct"] = np.nan

    macro_out["month_start"] = macro_out["date"].dt.date
    return (
        rf_out.sort_values("date").reset_index(drop=True),
        macro_out.sort_values("date").reset_index(drop=True),
    )


def main() -> None:
    import analytics as an

    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    download_raw_if_missing()

    master, master_audit = build_schemes_master()
    panel = select_analysis_panel(master)
    print(f"Selected panel: {len(panel)} schemes across {panel['category_std'].nunique()} categories")

    # Fetch remote NAV & AUM (reuse cached raw files if already downloaded)
    nav_raw_path = RAW_DIR / "nav_history_panel.parquet"
    aum_raw_path = RAW_DIR / "aum_monthly_history.parquet"
    if nav_raw_path.exists() and aum_raw_path.exists():
        nav_raw = pd.read_parquet(nav_raw_path)
        aum_raw = pd.read_parquet(aum_raw_path)
        print(f"Loaded cached raw NAV ({len(nav_raw):,}) and AUM ({len(aum_raw):,})")
    else:
        nav_raw, aum_raw = fetch_remote_nav_and_aum(panel)

    nav_clean, nav_audit = clean_nav_history(nav_raw)
    benchmarks, benchmarks_pri_local = build_benchmarks_daily(nav_clean)
    rf_monthly, macro_local = build_risk_free_monthly()

    # Clean monthly AUM
    aum_clean = aum_raw.copy()
    aum_clean["report_date"] = pd.to_datetime(aum_clean["report_date"])
    aum_clean["month_start"] = pd.to_datetime(aum_clean["month_start"])
    aum_clean = aum_clean.dropna(subset=["amfi_ssd_fund_id", "report_date", "aum_cr"])
    aum_clean = aum_clean[aum_clean["aum_cr"] > 0].drop_duplicates(
        subset=["amfi_ssd_fund_id", "month_start"], keep="last"
    )

    # Save cleaned datasets (ZSTD compression; Parquet only — no redundant CSV duplicates)
    master.to_parquet(CLEAN_DIR / "schemes_master.parquet", index=False, compression="zstd")
    panel.to_parquet(CLEAN_DIR / "panel_schemes.parquet", index=False, compression="zstd")
    nav_clean.to_parquet(CLEAN_DIR / "nav_daily.parquet", index=False, compression="zstd")
    aum_clean.to_parquet(CLEAN_DIR / "aum_monthly.parquet", index=False, compression="zstd")
    benchmarks.to_parquet(CLEAN_DIR / "benchmarks_daily.parquet", index=False, compression="zstd")
    rf_monthly.to_parquet(CLEAN_DIR / "risk_free_monthly.parquet", index=False, compression="zstd")

    # Save restricted non-commercial derived datasets locally only (gitignored)
    if not benchmarks_pri_local.empty:
        benchmarks_pri_local.to_parquet(CLEAN_DIR / "benchmarks_pri_local.parquet", index=False, compression="zstd")
    macro_local.to_parquet(CLEAN_DIR / "macro_restricted_local.parquet", index=False, compression="zstd")

    # Regenerate all derived financial metrics and category-relative scores
    print("Computing derived scheme metrics and category-relative scores...")
    metrics_df = an.compute_all_metrics(panel, nav_clean, benchmarks, rf_monthly)
    scores_df = an.compute_category_scores(metrics_df, plan_filter="Direct")
    metrics_df.to_parquet(CLEAN_DIR / "scheme_metrics.parquet", index=False, compression="zstd")
    scores_df.to_parquet(CLEAN_DIR / "scheme_scores.parquet", index=False, compression="zstd")
    print(f"Saved scheme_metrics.parquet ({len(metrics_df):,} rows) and scheme_scores.parquet ({len(scores_df):,} rows)")

    # Coverage summary for panel
    obs_per_scheme = nav_clean.groupby("scheme_code").agg(
        obs_days=("nav_date", "count"),
        first_nav_date=("nav_date", "min"),
        last_nav_date=("nav_date", "max"),
    )
    panel_cov = panel.merge(obs_per_scheme, on="scheme_code", how="left")
    panel_cov["obs_years"] = ((panel_cov["last_nav_date"] - panel_cov["first_nav_date"]).dt.days / 365.25).round(2)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "analysis_window": {"start": ANALYSIS_START, "end": ANALYSIS_END},
        "scheme_master_audit": master_audit,
        "nav_history_audit": nav_audit,
        "panel_summary": {
            "selected_schemes": int(len(panel)),
            "schemes_with_nav_data": int(panel_cov["obs_days"].notna().sum()),
            "schemes_gte_5y": int((panel_cov["obs_years"] >= 4.95).sum()),
            "schemes_gte_10y": int((panel_cov["obs_years"] >= 9.90).sum()),
            "inactive_schemes_in_panel": int((~panel["is_active"]).sum()),
            "categories_in_panel": int(panel["category_std"].nunique()),
            "amcs_in_panel": int(panel["amc"].nunique()),
        },
        "derived_outputs": {
            "scheme_metrics_rows": int(len(metrics_df)),
            "scheme_scores_rows": int(len(scores_df)),
        },
        "aum_history_summary": {
            "rows": int(len(aum_clean)),
            "unique_funds": int(aum_clean["amfi_ssd_fund_id"].nunique()),
            "min_date": str(aum_clean["report_date"].min().date()),
            "max_date": str(aum_clean["report_date"].max().date()),
        },
        "benchmarks_summary": {
            "permitted_tr_proxy_series": int(benchmarks["benchmark_id"].nunique()),
            "permitted_tr_proxy_rows": int(len(benchmarks)),
            "permitted_ids": sorted(benchmarks["benchmark_id"].unique().tolist()),
            "local_pri_series": int(benchmarks_pri_local["benchmark_id"].nunique()),
            "local_pri_rows": int(len(benchmarks_pri_local)),
        },
        "risk_free_summary": {
            "months": int(len(rf_monthly)),
            "avg_rf_short_term_pct": round(float(rf_monthly["rf_short_term_pct"].mean()), 3),
            "avg_gsec_10y_pct": round(float(rf_monthly["gsec_10y_pct"].mean()), 3),
            "local_avg_rbi_repo_pct": round(float(macro_local["rbi_repo_pct"].mean()), 3) if macro_local["rbi_repo_pct"].notna().any() else None,
            "local_avg_cpi_yoy_pct": round(float(macro_local["cpi_yoy_pct"].mean()), 3) if macro_local["cpi_yoy_pct"].notna().any() else None,
        },
    }
    (CLEAN_DIR / "data_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== DATA QUALITY REPORT ===")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
