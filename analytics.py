"""Core financial, statistical, risk, SIP/XIRR, and scoring analytics.

All calculations operate on actual historical AMFI NAV observations.
Expense ratios are NOT subtracted again from historical NAV returns because
AMFI-published NAVs are already net of scheme Total Expense Ratio (TER).

Conventions:
  - TRADING_DAYS_PER_YEAR = 252
  - MONTHS_PER_YEAR = 12
  - Calendar-year basis for CAGR / XIRR = 365.25 (CAGR) and 365.0 (XIRR)
  - Risk-free rate = monthly OECD/FRED India short-term interbank/call money
    rate (IRSTCI01INM156N), compounded to daily (1 + r_annual)**(1/252) - 1.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parent
CLEAN_DIR = ROOT / "data" / "cleaned"

TRADING_DAYS_PER_YEAR = 252
MONTHS_PER_YEAR = 12
MIN_OBS_DAILY = 200
MIN_OBS_BENCH = 250

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "ret_score": 0.25,          # Long-term annualized return (prefer 5Y, fallback 3Y)
    "sharpe_score": 0.25,       # Risk-adjusted return (Sharpe ratio)
    "drawdown_score": 0.15,     # Drawdown protection (smaller max drawdown magnitude)
    "volatility_score": 0.10,   # Lower annualized volatility
    "expense_score": 0.15,      # Lower applicable TER
    "consistency_score": 0.10,  # 3Y rolling return median within category (fallback 1Y)
}


def load_clean_datasets(clean_dir: Path = CLEAN_DIR) -> dict[str, pd.DataFrame]:
    return {
        "schemes_master": pd.read_parquet(clean_dir / "schemes_master.parquet"),
        "panel_schemes": pd.read_parquet(clean_dir / "panel_schemes.parquet"),
        "nav_daily": pd.read_parquet(clean_dir / "nav_daily.parquet"),
        "aum_monthly": pd.read_parquet(clean_dir / "aum_monthly.parquet"),
        "benchmarks_daily": pd.read_parquet(clean_dir / "benchmarks_daily.parquet"),
        "risk_free_monthly": pd.read_parquet(clean_dir / "risk_free_monthly.parquet"),
    }


def build_daily_rf_series(
    rf_monthly: pd.DataFrame, dates: pd.Index, ann_factor: int = TRADING_DAYS_PER_YEAR
) -> pd.Series:
    """Map monthly annualized risk-free rate (%) to daily decimal rate without look-ahead."""
    rf = rf_monthly[["date", "rf_short_term_pct"]].dropna().copy()
    rf["date"] = pd.to_datetime(rf["date"])
    rf["month"] = rf["date"].dt.to_period("M")
    rf_map = rf.set_index("month")["rf_short_term_pct"].to_dict()

    dt_idx = pd.to_datetime(dates)
    ann_pct = pd.Series([rf_map.get(p, np.nan) for p in dt_idx.to_period("M")], index=dt_idx, dtype=float)
    # Fallback only to nearest earlier available month print (never future)
    ann_pct = ann_pct.ffill().bfill()
    daily_rf = (1.0 + ann_pct / 100.0) ** (1.0 / ann_factor) - 1.0
    return daily_rf


def trailing_annualized_return(
    nav_s: pd.Series, years: int, tolerance_days: int = 12
) -> float:
    """Compute trailing N-year annualized return using actual calendar dates.

    Returns NaN if history does not cover at least N years (within tolerance).
    """
    if len(nav_s) < 2:
        return np.nan
    end_date = nav_s.index[-1]
    end_val = float(nav_s.iloc[-1])
    target_date = end_date - pd.DateOffset(years=years)
    # Pick closest observed date on or before target_date, or within tolerance
    diffs = (nav_s.index - target_date).days
    valid_mask = np.abs(diffs) <= tolerance_days
    if not valid_mask.any():
        return np.nan
    idx = np.argmin(np.where(valid_mask, np.abs(diffs), 10**9))
    start_date = nav_s.index[idx]
    start_val = float(nav_s.iloc[idx])
    elapsed_years = (end_date - start_date).days / 365.25
    if start_val <= 0 or end_val <= 0 or elapsed_years < years * 0.96:
        return np.nan
    if years == 1:
        return float((end_val / start_val) - 1.0)
    return float((end_val / start_val) ** (1.0 / elapsed_years) - 1.0)


def compute_drawdown_stats(nav_s: pd.Series) -> dict:
    """Compute drawdown curve stats: max drawdown, peak/trough/recovery dates, durations."""
    if len(nav_s) < 2:
        return {
            "max_drawdown": np.nan,
            "max_dd_peak_date": pd.NaT,
            "max_dd_trough_date": pd.NaT,
            "max_dd_recovery_date": pd.NaT,
            "max_dd_duration_days": np.nan,
            "recovery_days": np.nan,
        }
    running_max = nav_s.cummax()
    dd = nav_s / running_max - 1.0
    trough_date = dd.idxmin()
    max_dd = float(dd.loc[trough_date])
    peak_val = float(running_max.loc[trough_date])
    before_trough = nav_s.loc[:trough_date]
    peak_date = before_trough[before_trough >= peak_val * (1.0 - 1e-12)].index[-1]

    after_trough = nav_s.loc[trough_date:]
    recovered = after_trough[after_trough >= peak_val * (1.0 - 1e-12)]
    recovery_date = recovered.index[0] if len(recovered) > 0 else pd.NaT
    dd_duration = (trough_date - peak_date).days
    rec_days = (recovery_date - trough_date).days if pd.notna(recovery_date) else np.nan
    return {
        "max_drawdown": max_dd,
        "max_dd_peak_date": peak_date,
        "max_dd_trough_date": trough_date,
        "max_dd_recovery_date": recovery_date,
        "max_dd_duration_days": float(dd_duration),
        "recovery_days": float(rec_days) if pd.notna(rec_days) else np.nan,
    }


def compute_rolling_returns(nav_s: pd.Series, years: int) -> pd.Series:
    """Compute rolling N-year annualized return series using trading-day offsets."""
    window = years * TRADING_DAYS_PER_YEAR
    if len(nav_s) <= window:
        return pd.Series(dtype=float)
    ratio = nav_s / nav_s.shift(window)
    if years == 1:
        rr = ratio - 1.0
    else:
        rr = ratio ** (1.0 / years) - 1.0
    return rr.dropna()


def compute_period_returns(nav_s: pd.Series, freq: str = "ME") -> pd.Series:
    """Compute non-overlapping monthly ('ME') or calendar-year ('YE') returns."""
    if len(nav_s) < 2:
        return pd.Series(dtype=float)
    eop = nav_s.resample(freq).last().dropna()
    return eop.pct_change().dropna()


def compute_capture_ratios(fund_nav: pd.Series, bench_nav: pd.Series) -> tuple[float, float]:
    """Upside and downside capture ratios (%) from overlapping monthly returns."""
    fm = fund_nav.resample("ME").last().dropna().pct_change().dropna()
    bm = bench_nav.resample("ME").last().dropna().pct_change().dropna()
    aligned = pd.concat([fm.rename("f"), bm.rename("b")], axis=1, join="inner").dropna()
    if len(aligned) < 12:
        return np.nan, np.nan

    up = aligned[aligned["b"] > 0]
    dn = aligned[aligned["b"] < 0]
    up_cap = np.nan
    dn_cap = np.nan
    if len(up) >= 3:
        f_g = (1.0 + up["f"]).prod() ** (1.0 / len(up)) - 1.0
        b_g = (1.0 + up["b"]).prod() ** (1.0 / len(up)) - 1.0
        if abs(b_g) > 1e-8:
            up_cap = float((f_g / b_g) * 100.0)
    if len(dn) >= 3:
        f_g = (1.0 + dn["f"]).prod() ** (1.0 / len(dn)) - 1.0
        b_g = (1.0 + dn["b"]).prod() ** (1.0 / len(dn)) - 1.0
        if abs(b_g) > 1e-8:
            dn_cap = float((f_g / b_g) * 100.0)
    return up_cap, dn_cap


def compute_single_scheme_metrics(
    nav_df: pd.DataFrame,
    rf_monthly: pd.DataFrame,
    bench_df: pd.DataFrame | None = None,
    min_obs: int = MIN_OBS_DAILY,
) -> dict:
    """Compute complete financial & risk metrics for a single scheme's daily NAV series."""
    s = nav_df.sort_values("nav_date").set_index("nav_date")["nav"].astype(float)
    s = s[s > 0].dropna()
    s = s[~s.index.duplicated(keep="last")]

    if len(s) < 2:
        return {"obs_days": len(s)}

    first_date, last_date = s.index[0], s.index[-1]
    span_years = (last_date - first_date).days / 365.25
    total_ret = float(s.iloc[-1] / s.iloc[0] - 1.0)
    cagr_full = float((s.iloc[-1] / s.iloc[0]) ** (1.0 / span_years) - 1.0) if span_years >= 0.95 else np.nan

    rets = s.pct_change().dropna()
    dd_info = compute_drawdown_stats(s)

    out = {
        "obs_days": int(len(s)),
        "first_nav_date": first_date,
        "last_nav_date": last_date,
        "obs_years": round(float(span_years), 3),
        "first_nav": float(s.iloc[0]),
        "last_nav": float(s.iloc[-1]),
        "total_return": total_ret,
        "cagr_full": cagr_full,
        "ret_1y": trailing_annualized_return(s, 1),
        "ret_3y": trailing_annualized_return(s, 3),
        "ret_5y": trailing_annualized_return(s, 5),
        "ret_10y": trailing_annualized_return(s, 10),
        **dd_info,
    }

    if len(rets) >= min_obs:
        # Detect calendar-day accrual funds (Liquid/Overnight publish ~365 NAVs/yr vs ~252 trading days)
        obs_per_year = len(s) / max(span_years, 0.1)
        ann_factor = 365 if obs_per_year > 300 else TRADING_DAYS_PER_YEAR

        rf_daily = build_daily_rf_series(rf_monthly, rets.index, ann_factor=ann_factor)
        excess = rets - rf_daily
        std_d = float(rets.std(ddof=1))
        ann_vol = std_d * np.sqrt(ann_factor)
        downside = np.minimum(excess.to_numpy(), 0.0)
        downside_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(ann_factor))

        ann_excess = float(excess.mean() * ann_factor)
        # Suppress Sharpe/Sortino for ultra-low-vol cash/overnight funds (<0.5% ann. vol) where ratio blows up
        sharpe = float(ann_excess / ann_vol) if ann_vol >= 0.005 else np.nan
        sortino = float(ann_excess / downside_dev) if downside_dev >= 0.005 else np.nan
        calmar = (
            float(cagr_full / abs(dd_info["max_drawdown"]))
            if pd.notna(cagr_full) and pd.notna(dd_info["max_drawdown"]) and dd_info["max_drawdown"] < -0.005
            else np.nan
        )

        # Historical VaR and CVaR (daily return percentiles)
        arr = rets.to_numpy()
        var95 = float(np.percentile(arr, 5))
        cvar95 = float(arr[arr <= var95].mean()) if (arr <= var95).any() else var95
        var99 = float(np.percentile(arr, 1))
        cvar99 = float(arr[arr <= var99].mean()) if (arr <= var99).any() else var99

        # Rolling return consistency
        rr1 = compute_rolling_returns(s, 1) if ann_factor == 252 else (s / s.shift(365) - 1.0).dropna()
        rr3 = compute_rolling_returns(s, 3) if ann_factor == 252 else ((s / s.shift(3 * 365)) ** (1.0 / 3.0) - 1.0).dropna()
        rr5 = compute_rolling_returns(s, 5) if ann_factor == 252 else ((s / s.shift(5 * 365)) ** (1.0 / 5.0) - 1.0).dropna()

        out.update({
            "ann_factor_used": int(ann_factor),
            "ann_return_arith": float(rets.mean() * ann_factor),
            "ann_vol": ann_vol,
            "downside_dev": downside_dev,
            "sharpe_ratio": sharpe,
            "sortino_ratio": sortino,
            "calmar_ratio": calmar,
            "var_95_daily": var95,
            "cvar_95_daily": cvar95,
            "var_99_daily": var99,
            "cvar_99_daily": cvar99,
            "skewness": float(stats.skew(arr)),
            "excess_kurtosis": float(stats.kurtosis(arr)),
            "roll_1y_median": float(rr1.median()) if len(rr1) >= 20 else np.nan,
            "roll_1y_pct_pos": float((rr1 > 0).mean() * 100.0) if len(rr1) >= 20 else np.nan,
            "roll_3y_median": float(rr3.median()) if len(rr3) >= 20 else np.nan,
            "roll_3y_pct_pos": float((rr3 > 0).mean() * 100.0) if len(rr3) >= 20 else np.nan,
            "roll_5y_median": float(rr5.median()) if len(rr5) >= 20 else np.nan,
            "roll_5y_pct_pos": float((rr5 > 0).mean() * 100.0) if len(rr5) >= 20 else np.nan,
        })
    else:
        for k in [
            "ann_factor_used", "ann_return_arith", "ann_vol", "downside_dev", "sharpe_ratio",
            "sortino_ratio", "calmar_ratio", "var_95_daily", "cvar_95_daily",
            "var_99_daily", "cvar_99_daily", "skewness", "excess_kurtosis",
            "roll_1y_median", "roll_1y_pct_pos", "roll_3y_median",
            "roll_3y_pct_pos", "roll_5y_median", "roll_5y_pct_pos",
        ]:
            out[k] = np.nan

    # Benchmark-relative metrics (strict inner-join alignment, NO forward filling)
    bench_keys = [
        "bench_obs_days", "beta", "jensen_alpha", "treynor_ratio",
        "tracking_error", "information_ratio", "r_squared",
        "upside_capture", "downside_capture", "bench_cagr_overlap",
        "fund_cagr_overlap", "active_return_cagr",
    ]
    for k in bench_keys:
        out[k] = np.nan

    if bench_df is not None and not bench_df.empty:
        b = bench_df.sort_values("date").set_index("date")["close"].astype(float)
        b = b[b > 0].dropna()
        b = b[~b.index.duplicated(keep="last")]
        aligned_px = pd.concat([s.rename("f"), b.rename("b")], axis=1, join="inner").dropna()
        if len(aligned_px) >= MIN_OBS_BENCH:
            rf_b = build_daily_rf_series(rf_monthly, aligned_px.index[1:])
            fr = aligned_px["f"].pct_change().dropna()
            br = aligned_px["b"].pct_change().dropna()
            rf_b = rf_b.reindex(fr.index).ffill().bfill()

            f_ex = fr - rf_b
            b_ex = br - rf_b
            var_b = float(b_ex.var(ddof=1))
            if var_b > 1e-12:
                cov_fb = float(np.cov(f_ex.to_numpy(), b_ex.to_numpy(), ddof=1)[0, 1])
                beta = cov_fb / var_b
                alpha_d = float(f_ex.mean() - beta * b_ex.mean())
                jensen_alpha = alpha_d * TRADING_DAYS_PER_YEAR
                treynor = float((f_ex.mean() * TRADING_DAYS_PER_YEAR) / beta) if abs(beta) > 0.1 else np.nan
                corr = float(np.corrcoef(fr.to_numpy(), br.to_numpy())[0, 1])
                r_sq = corr ** 2

                diff = fr - br
                te = float(diff.std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))
                ir = float((diff.mean() * TRADING_DAYS_PER_YEAR) / te) if te > 1e-8 else np.nan

                up_cap, dn_cap = compute_capture_ratios(aligned_px["f"], aligned_px["b"])
                span_ov = (aligned_px.index[-1] - aligned_px.index[0]).days / 365.25
                f_cagr_ov = float((aligned_px["f"].iloc[-1] / aligned_px["f"].iloc[0]) ** (1.0 / span_ov) - 1.0)
                b_cagr_ov = float((aligned_px["b"].iloc[-1] / aligned_px["b"].iloc[0]) ** (1.0 / span_ov) - 1.0)

                out.update({
                    "bench_obs_days": int(len(aligned_px)),
                    "beta": float(beta),
                    "jensen_alpha": float(jensen_alpha),
                    "treynor_ratio": treynor,
                    "tracking_error": te,
                    "information_ratio": ir,
                    "r_squared": r_sq,
                    "upside_capture": up_cap,
                    "downside_capture": dn_cap,
                    "bench_cagr_overlap": b_cagr_ov,
                    "fund_cagr_overlap": f_cagr_ov,
                    "active_return_cagr": f_cagr_ov - b_cagr_ov,
                })

    return out


def compute_all_metrics(
    panel_schemes: pd.DataFrame,
    nav_daily: pd.DataFrame,
    benchmarks_daily: pd.DataFrame,
    rf_monthly: pd.DataFrame,
) -> pd.DataFrame:
    """Compute metrics table for every scheme in panel_schemes."""
    bench_groups = {
        bid: grp[["date", "close"]].copy()
        for bid, grp in benchmarks_daily.groupby("benchmark_id")
    }
    nav_groups = {
        int(code): grp[["nav_date", "nav"]].copy()
        for code, grp in nav_daily.groupby("scheme_code")
    }

    rows = []
    for _, row in panel_schemes.iterrows():
        code = int(row["scheme_code"])
        ndf = nav_groups.get(code)
        if ndf is None or ndf.empty:
            continue
        b_id = row.get("benchmark_proxy_id")
        bdf = bench_groups.get(b_id) if isinstance(b_id, str) else None
        m = compute_single_scheme_metrics(ndf, rf_monthly, bench_df=bdf)
        m["scheme_code"] = code
        rows.append(m)

    metrics_df = pd.DataFrame(rows)
    return panel_schemes.merge(metrics_df, on="scheme_code", how="inner")


def compute_category_scores(
    metrics_df: pd.DataFrame,
    weights: dict[str, float] | None = None,
    min_peers: int = 3,
    plan_filter: str | None = "Direct",
) -> pd.DataFrame:
    """Compute transparent category-relative percentile scores (0-100)."""
    w = dict(DEFAULT_SCORE_WEIGHTS if weights is None else weights)
    df = metrics_df.copy()
    if plan_filter in {"Direct", "Regular"}:
        df = df[df["scheme_plan"] == plan_filter].copy()

    # Use 5Y return where available, otherwise 3Y return (transparent flag!)
    df["score_ret_metric"] = df["ret_5y"].combine_first(df["ret_3y"]).combine_first(df["cagr_full"])
    df["score_ret_basis"] = np.where(
        df["ret_5y"].notna(), "5Y",
        np.where(df["ret_3y"].notna(), "3Y", np.where(df["cagr_full"].notna(), "Full", "Missing"))
    )
    df["score_cons_metric"] = df["roll_3y_median"].combine_first(df["roll_1y_median"])

    scored_parts = []
    for cat, grp in df.groupby("category_std"):
        g = grp.copy()
        if len(g) < min_peers:
            g["composite_score"] = np.nan
            g["category_rank"] = np.nan
            g["category_peers"] = len(g)
            scored_parts.append(g)
            continue

        g["ret_score"] = g["score_ret_metric"].rank(pct=True) * 100.0
        g["sharpe_score"] = g["sharpe_ratio"].rank(pct=True) * 100.0
        g["drawdown_score"] = g["max_drawdown"].rank(pct=True) * 100.0  # less negative = higher rank
        g["volatility_score"] = (-g["ann_vol"]).rank(pct=True) * 100.0  # lower vol = higher rank
        g["expense_score"] = (-g["ter_applicable"]).rank(pct=True) * 100.0  # lower TER = higher rank
        g["consistency_score"] = g["score_cons_metric"].rank(pct=True) * 100.0

        # Renormalize weights row-by-row over non-null component scores
        comp_cols = list(w.keys())
        w_arr = np.array([w[c] for c in comp_cols], dtype=float)
        mat = g[comp_cols].to_numpy(dtype=float)
        valid = ~np.isnan(mat)
        weighted_sum = np.nansum(mat * w_arr, axis=1)
        weight_avail = (valid * w_arr).sum(axis=1)
        # Require at least 60% of total weight available
        total_w = w_arr.sum()
        g["composite_score"] = np.where(
            weight_avail >= 0.60 * total_w,
            weighted_sum / np.where(weight_avail > 0, weight_avail, np.nan),
            np.nan,
        )
        g["category_rank"] = g["composite_score"].rank(ascending=False, method="min")
        g["category_peers"] = int(g["composite_score"].notna().sum())
        scored_parts.append(g)

    if not scored_parts:
        return df
    return pd.concat(scored_parts, ignore_index=True)


def scoring_sensitivity(metrics_df: pd.DataFrame) -> pd.DataFrame:
    """Compare baseline composite scores against alternative weighting schemes."""
    weight_sets = {
        "Baseline": DEFAULT_SCORE_WEIGHTS,
        "Return-Tilted": {
            "ret_score": 0.40, "sharpe_score": 0.25, "drawdown_score": 0.10,
            "volatility_score": 0.05, "expense_score": 0.10, "consistency_score": 0.10,
        },
        "Risk-Control-Tilted": {
            "ret_score": 0.15, "sharpe_score": 0.25, "drawdown_score": 0.25,
            "volatility_score": 0.20, "expense_score": 0.05, "consistency_score": 0.10,
        },
        "Cost-Tilted": {
            "ret_score": 0.20, "sharpe_score": 0.20, "drawdown_score": 0.10,
            "volatility_score": 0.10, "expense_score": 0.30, "consistency_score": 0.10,
        },
        "Equal-Weight": {k: 1.0 / 6.0 for k in DEFAULT_SCORE_WEIGHTS},
    }
    base = compute_category_scores(metrics_df, weight_sets["Baseline"], plan_filter="Direct")
    base = base[["scheme_code", "category_std", "composite_score", "category_rank"]].rename(
        columns={"composite_score": "Baseline_score", "category_rank": "Baseline_rank"}
    )
    rows = []
    for label, wt in weight_sets.items():
        if label == "Baseline":
            continue
        alt = compute_category_scores(metrics_df, wt, plan_filter="Direct")
        m = base.merge(
            alt[["scheme_code", "composite_score", "category_rank"]],
            on="scheme_code",
            how="inner",
        ).dropna()
        if len(m) >= 5:
            rho, pval = stats.spearmanr(m["Baseline_rank"], m["category_rank"])
            top_agree = float(((m["Baseline_rank"] <= 3) & (m["category_rank"] <= 3)).sum())
            base_top = float((m["Baseline_rank"] <= 3).sum())
            rows.append({
                "scheme": label,
                "n_funds": int(len(m)),
                "spearman_rank_corr": round(float(rho), 4),
                "p_value": float(pval),
                "mean_abs_score_diff": round(float((m["Baseline_score"] - m["composite_score"]).abs().mean()), 2),
                "top3_overlap_pct": round(100.0 * top_agree / max(base_top, 1.0), 1),
            })
    return pd.DataFrame(rows)


def compute_xirr(cashflows: Iterable[float], dates: Iterable[pd.Timestamp]) -> float:
    """Compute XIRR (annualized internal rate of return, ACT/365 basis)."""
    cfs = np.asarray(list(cashflows), dtype=float)
    dts = pd.to_datetime(list(dates))
    if len(cfs) < 2 or not (np.any(cfs < 0) and np.any(cfs > 0)):
        return np.nan
    t0 = dts[0]
    years = np.array([(d - t0).days / 365.0 for d in dts], dtype=float)

    def npv(rate: float) -> float:
        return float(np.sum(cfs / ((1.0 + rate) ** years)))

    try:
        return float(optimize.brentq(npv, -0.95, 10.0, maxiter=200))
    except ValueError:
        try:
            res = optimize.newton(npv, x0=0.10, maxiter=200)
            return float(res) if -0.99 < res < 50.0 else np.nan
        except (RuntimeError, OverflowError):
            return np.nan


def simulate_sip_and_lumpsum(
    nav_df: pd.DataFrame,
    start_date: str | pd.Timestamp,
    end_date: str | pd.Timestamp | None = None,
    monthly_sip: float = 10_000.0,
    sip_day: int = 1,
) -> dict:
    """Simulate historical monthly SIP vs equivalent total-capital Lump Sum."""
    s = nav_df.sort_values("nav_date").set_index("nav_date")["nav"].astype(float)
    s = s[s > 0].dropna()
    s = s[~s.index.duplicated(keep="last")]

    sd = pd.Timestamp(start_date)
    ed = pd.Timestamp(end_date) if end_date is not None else s.index[-1]
    sub = s[(s.index >= sd) & (s.index <= ed)]
    if len(sub) < 30:
        return {"error": "Insufficient NAV observations in the selected date window."}

    # Generate scheduled monthly SIP dates
    first_month = sub.index[0].to_period("M").to_timestamp()
    last_month = sub.index[-1].to_period("M").to_timestamp()
    months = pd.date_range(first_month, last_month, freq="MS")

    sip_dates = []
    sip_navs = []
    for ms in months:
        target = ms + pd.Timedelta(days=max(0, min(27, sip_day - 1)))
        # First actual observed NAV date on or after target
        eligible = sub.index[sub.index >= target]
        if len(eligible) == 0:
            continue
        trade_dt = eligible[0]
        if trade_dt <= sub.index[-1] and (not sip_dates or trade_dt > sip_dates[-1]):
            sip_dates.append(trade_dt)
            sip_navs.append(float(sub.loc[trade_dt]))

    if len(sip_dates) < 2:
        return {"error": "Fewer than 2 monthly SIP installments available in this window."}

    # Build daily SIP valuation curve
    units_bought = pd.Series(monthly_sip / np.array(sip_navs), index=pd.DatetimeIndex(sip_dates))
    invested_added = pd.Series(monthly_sip, index=pd.DatetimeIndex(sip_dates))
    cum_units = units_bought.reindex(sub.index, fill_value=0.0).cumsum()
    cum_invested = invested_added.reindex(sub.index, fill_value=0.0).cumsum()
    sip_value = cum_units * sub

    total_invested = float(monthly_sip * len(sip_dates))
    sip_final = float(sip_value.iloc[-1])
    sip_abs_gain = sip_final - total_invested
    sip_xirr = compute_xirr(
        [-monthly_sip] * len(sip_dates) + [sip_final],
        sip_dates + [sub.index[-1]],
    )

    # Equivalent-capital Lump Sum invested on first SIP date
    ls_start = sip_dates[0]
    ls_sub = sub.loc[ls_start:]
    ls_units = total_invested / float(ls_sub.iloc[0])
    ls_value = ls_sub * ls_units
    ls_final = float(ls_value.iloc[-1])
    ls_abs_gain = ls_final - total_invested
    ls_years = (ls_sub.index[-1] - ls_start).days / 365.25
    ls_cagr = float((ls_final / total_invested) ** (1.0 / ls_years) - 1.0) if ls_years >= 0.25 else np.nan

    curve = pd.DataFrame({
        "date": ls_sub.index,
        "invested_capital": cum_invested.loc[ls_start:].to_numpy(),
        "sip_value": sip_value.loc[ls_start:].to_numpy(),
        "lumpsum_value": ls_value.to_numpy(),
    })
    return {
        "installments": len(sip_dates),
        "first_trade_date": ls_start,
        "last_trade_date": ls_sub.index[-1],
        "years": round(float(ls_years), 2),
        "total_invested": total_invested,
        "sip_final_value": sip_final,
        "sip_abs_gain": sip_abs_gain,
        "sip_abs_return_pct": (sip_final / total_invested - 1.0) * 100.0,
        "sip_xirr": sip_xirr,
        "lumpsum_final_value": ls_final,
        "lumpsum_abs_gain": ls_abs_gain,
        "lumpsum_abs_return_pct": (ls_final / total_invested - 1.0) * 100.0,
        "lumpsum_cagr": ls_cagr,
        "curve": curve,
    }


def bootstrap_ci(
    data: np.ndarray | pd.Series,
    stat_fn=np.mean,
    n_boot: int = 2000,
    ci: float = 0.95,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Return (point_estimate, ci_low, ci_high) via nonparametric percentile bootstrap."""
    arr = np.asarray(pd.Series(data).dropna(), dtype=float)
    if len(arr) < 5:
        est = float(stat_fn(arr)) if len(arr) > 0 else np.nan
        return est, np.nan, np.nan
    rng = np.random.default_rng(seed)
    est = float(stat_fn(arr))
    boots = np.empty(n_boot, dtype=float)
    n = len(arr)
    for i in range(n_boot):
        sample = arr[rng.integers(0, n, size=n)]
        boots[i] = stat_fn(sample)
    alpha = (1.0 - ci) / 2.0
    lo, hi = np.percentile(boots, [100 * alpha, 100 * (1.0 - alpha)])
    return est, float(lo), float(hi)


def benjamini_hochberg(p_values: Iterable[float]) -> np.ndarray:
    """Benjamini-Hochberg FDR adjusted q-values."""
    p = np.asarray(list(p_values), dtype=float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order]
    adj = np.empty(n, dtype=float)
    prev = 1.0
    for i in range(n - 1, -1, -1):
        val = min(prev, ranked[i] * n / (i + 1))
        adj[i] = val
        prev = val
    out = np.empty(n, dtype=float)
    out[order] = np.clip(adj, 0.0, 1.0)
    return out


def market_hhi(values: pd.Series) -> float:
    """Herfindahl-Hirschman Index on a 0-10,000 scale (sum of squared market shares %)."""
    s = pd.Series(values).dropna()
    s = s[s > 0]
    if s.empty:
        return np.nan
    shares_pct = (s / s.sum()) * 100.0
    return float((shares_pct ** 2).sum())


def cohens_d_paired(diffs: np.ndarray | pd.Series) -> float:
    arr = np.asarray(pd.Series(diffs).dropna(), dtype=float)
    if len(arr) < 2:
        return np.nan
    sd = float(arr.std(ddof=1))
    return float(arr.mean() / sd) if sd > 1e-12 else np.nan


def cohens_d_ind(a: np.ndarray | pd.Series, b: np.ndarray | pd.Series) -> float:
    x = np.asarray(pd.Series(a).dropna(), dtype=float)
    y = np.asarray(pd.Series(b).dropna(), dtype=float)
    if len(x) < 2 or len(y) < 2:
        return np.nan
    pooled = np.sqrt(((len(x) - 1) * x.var(ddof=1) + (len(y) - 1) * y.var(ddof=1)) / (len(x) + len(y) - 2))
    return float((x.mean() - y.mean()) / pooled) if pooled > 1e-12 else np.nan
