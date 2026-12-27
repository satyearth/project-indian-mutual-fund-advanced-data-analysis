"""Indian Mutual Fund — Advanced Data Analysis | Interactive Streamlit Dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import analytics as an

st.set_page_config(
    page_title="Indian Mutual Fund — Advanced Data Analysis",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="auto",
)

ROOT = Path(__file__).resolve().parent
CLEAN_DIR = ROOT / "data" / "cleaned"

NAVY = "#1B2A4A"
TEAL = "#0F766E"
COBALT = "#1D4ED8"
AMBER = "#D97706"
SLATE = "#475569"
VIOLET = "#7C3AED"
CRIMSON = "#DC2626"

ASSET_COLORS = {
    "Equity": TEAL,
    "Hybrid": VIOLET,
    "Debt": SLATE,
    "Other": AMBER,
}

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; max-width: 1380px; }
    h1, h2, h3 { color: #1B2A4A; letter-spacing: -0.02em; }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 14px 18px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .kpi-label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
        font-weight: 600;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 700;
        color: #1B2A4A;
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 0.76rem;
        color: #64748B;
        margin-top: 3px;
    }
    .note-box {
        background: #F1F5F9;
        border-left: 3px solid #0F766E;
        padding: 10px 14px;
        border-radius: 4px;
        font-size: 0.86rem;
        color: #334155;
        margin: 8px 0 16px 0;
    }
    .disclaimer {
        font-size: 0.74rem;
        color: #64748B;
        line-height: 1.4;
        border-top: 1px solid #E2E8F0;
        padding-top: 10px;
        margin-top: 14px;
    }
    div[data-testid="stSidebar"] {
        background-color: #FFFFFF;
        border-right: 1px solid #E2E8F0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi_card(label: str, value: str, sub: str = "") -> None:
    sub_html = f'<div class="kpi-sub">{sub}</div>' if sub else ""
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, height: int = 430) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=44, r=24, t=78, b=42),
        font=dict(family="Inter, Segoe UI, sans-serif", color="#334155", size=12),
        title=dict(font=dict(color=NAVY, size=15), y=0.96, yanchor="top"),
        hoverlabel=dict(bgcolor="#FFFFFF", font_color=NAVY, bordercolor="#CBD5E1"),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
    )
    fig.update_xaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1")
    return fig


def fmt_pct(val: float | None, decimals: int = 2) -> str:
    if val is None or pd.isna(val):
        return "N/A"
    return f"{val * 100:.{decimals}f}%"


@st.cache_data(show_spinner="Loading cleaned mutual fund datasets...")
def load_all() -> dict:
    master = pd.read_parquet(CLEAN_DIR / "schemes_master.parquet")
    panel = pd.read_parquet(CLEAN_DIR / "panel_schemes.parquet")
    nav = pd.read_parquet(CLEAN_DIR / "nav_daily.parquet")
    aum_m = pd.read_parquet(CLEAN_DIR / "aum_monthly.parquet")
    bench = pd.read_parquet(CLEAN_DIR / "benchmarks_daily.parquet")
    rf = pd.read_parquet(CLEAN_DIR / "risk_free_monthly.parquet")
    metrics = pd.read_parquet(CLEAN_DIR / "scheme_metrics.parquet")
    report = json.loads((CLEAN_DIR / "data_quality_report.json").read_text(encoding="utf-8"))
    return {
        "master": master,
        "panel": panel,
        "nav": nav,
        "aum_m": aum_m,
        "bench": bench,
        "rf": rf,
        "metrics": metrics,
        "report": report,
    }


D = load_all()
master = D["master"]
metrics = D["metrics"]
nav = D["nav"]
aum_m = D["aum_m"]
bench = D["bench"]
rf = D["rf"]
report = D["report"]

# ---------------------------------------------------------------------------
# Sidebar Navigation & Filters
# ---------------------------------------------------------------------------
st.sidebar.markdown("## Indian Mutual Fund Analytics")
st.sidebar.caption("Data window: Dec 2016 – Dec 2026 | AMFI & SEBI SSD")

PAGES = [
    "Executive Overview",
    "Fund Performance",
    "Risk Analytics",
    "Cost and AMC Analytics",
    "SIP and Lump-Sum Simulator",
    "Fund Comparison",
]
qp_page = st.query_params.get("page", None)
default_page_idx = PAGES.index(qp_page) if qp_page in PAGES else 0
page = st.sidebar.radio("Navigation", PAGES, index=default_page_idx)

st.sidebar.markdown("---")
st.sidebar.markdown("### Filters")

if st.sidebar.button("Reset Filters", width="stretch"):
    for k in ["f_plan", "f_groups", "f_cats", "f_amcs", "f_dates", "f_bench"]:
        if k in st.session_state:
            del st.session_state[k]
    st.rerun()

plan_choice = st.sidebar.selectbox(
    "Plan Type",
    ["Direct", "Regular", "Both"],
    index=0,
    key="f_plan",
)

all_groups = sorted(metrics["category_group"].dropna().unique().tolist())
sel_groups = st.sidebar.multiselect(
    "Asset Class",
    all_groups,
    default=all_groups,
    key="f_groups",
)

avail_cats = sorted(
    metrics[metrics["category_group"].isin(sel_groups)]["category_std"].dropna().unique().tolist()
)
sel_cats = st.sidebar.multiselect(
    "SEBI Category (blank = all)",
    avail_cats,
    default=[],
    key="f_cats",
)

avail_amcs = sorted(
    metrics[metrics["category_group"].isin(sel_groups)]["amc"].dropna().unique().tolist()
)
sel_amcs = st.sidebar.multiselect(
    "AMC (blank = all)",
    avail_amcs,
    default=[],
    key="f_amcs",
)

min_dt = nav["nav_date"].min().date()
max_dt = nav["nav_date"].max().date()
date_range = st.sidebar.date_input(
    "NAV Date Range",
    value=(min_dt, max_dt),
    min_value=min_dt,
    max_value=max_dt,
    key="f_dates",
)
start_dt = pd.Timestamp(date_range[0]) if isinstance(date_range, (list, tuple)) and len(date_range) >= 1 else pd.Timestamp(min_dt)
end_dt = pd.Timestamp(date_range[1]) if isinstance(date_range, (list, tuple)) and len(date_range) == 2 else pd.Timestamp(max_dt)

all_bench_options = {
    "NIFTY_50_TR_PROXY": "Nifty 50 (TR Proxy)",
    "NIFTY_NEXT_50_TR_PROXY": "Nifty Next 50 (TR Proxy)",
    "NIFTY_100_TR_PROXY": "Nifty 100 (TR Proxy)",
    "NIFTY_500_TR_PROXY": "Nifty 500 (TR Proxy)",
    "NIFTY_MIDCAP_150_TR_PROXY": "Nifty Midcap 150 (TR Proxy)",
    "NIFTY_SMALLCAP_250_TR_PROXY": "Nifty Smallcap 250 (TR Proxy)",
    "SENSEX_TR_PROXY": "BSE Sensex (TR Proxy)",
    "NIFTY_50": "Nifty 50 (Price Return)",
}
avail_bench_ids = set(bench["benchmark_id"].unique().tolist())
bench_options = {k: v for k, v in all_bench_options.items() if k in avail_bench_ids}
sel_bench = st.sidebar.selectbox(
    "Reference Benchmark",
    list(bench_options.keys()),
    format_func=lambda k: bench_options[k],
    index=0,
    key="f_bench",
)

st.sidebar.markdown(
    '<div class="disclaimer"><strong>Educational Use Only.</strong> '
    'This dashboard presents historical mutual fund data and statistical analytics '
    'for research and portfolio demonstration. Past performance does not guarantee future '
    'results. Nothing here constitutes personalized investment advice or a recommendation '
    'to buy, sell, or hold any security.</div>',
    unsafe_allow_html=True,
)

# Apply filters to panel metrics
f_metrics = metrics[metrics["category_group"].isin(sel_groups)].copy()
if plan_choice in {"Direct", "Regular"}:
    f_metrics = f_metrics[f_metrics["scheme_plan"] == plan_choice]
if sel_cats:
    f_metrics = f_metrics[f_metrics["category_std"].isin(sel_cats)]
if sel_amcs:
    f_metrics = f_metrics[f_metrics["amc"].isin(sel_amcs)]

# Deduplicated master universe for industry structure KPIs
dedup_master = master[master["fund_dedup_flag"] & master["aum_cr_all_plans"].notna()].copy()
f_dedup = dedup_master[dedup_master["category_group"].isin(sel_groups)].copy()
if sel_cats:
    f_dedup = f_dedup[f_dedup["category_std"].isin(sel_cats)]
if sel_amcs:
    f_dedup = f_dedup[f_dedup["amc"].isin(sel_amcs)]


# ---------------------------------------------------------------------------
# Page 1: Executive Overview
# ---------------------------------------------------------------------------
if page == "Executive Overview":
    st.title("Indian Mutual Fund — Executive Overview")
    st.caption(
        "Evidence-based analysis of the Indian mutual fund universe using AMFI daily NAVs, "
        "SEBI Scheme Summary Documents, TER filings, and benchmark total-return proxies."
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card(
            "Total MF Schemes",
            f"{len(master):,}",
            f"{report['scheme_master_audit']['active_schemes']:,} active | {report['scheme_master_audit']['inactive_schemes']:,} inactive",
        )
    with c2:
        kpi_card(
            "Asset Mgmt Companies",
            f"{master['amc'].nunique()}",
            f"{len(dedup_master):,} deduped funded families",
        )
    with c3:
        tot_aum_l = f_dedup["aum_cr_all_plans"].sum() / 1e5
        kpi_card(
            "Filtered Deduped AUM",
            f"₹{tot_aum_l:,.2f}L Cr",
            f"As of Dec 2026 | Zero double-counting",
        )
    with c4:
        med_5y = f_metrics["ret_5y"].median()
        kpi_card(
            "Median 5Y CAGR (Panel)",
            fmt_pct(med_5y),
            f"{f_metrics['ret_5y'].notna().sum()} schemes with ≥5Y history",
        )

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    col_l, col_r = st.columns([1.05, 1.45])
    with col_l:
        grp_sum = f_dedup.groupby("category_group", as_index=False)["aum_cr_all_plans"].sum()
        grp_sum["aum_lakh_cr"] = grp_sum["aum_cr_all_plans"] / 1e5
        fig_a = px.bar(
            grp_sum.sort_values("aum_lakh_cr", ascending=True),
            x="aum_lakh_cr",
            y="category_group",
            orientation="h",
            color="category_group",
            color_discrete_map=ASSET_COLORS,
            text=grp_sum.sort_values("aum_lakh_cr", ascending=True)["aum_lakh_cr"].map(lambda v: f"₹{v:.2f}L Cr"),
            title="Deduped AUM by Asset Class",
            labels={"aum_lakh_cr": "AUM (₹ Lakh Crore)", "category_group": ""},
        )
        fig_a.update_traces(textposition="outside", showlegend=False)
        fig_a.update_layout(xaxis_range=[0, grp_sum["aum_lakh_cr"].max() * 1.28 if len(grp_sum) else 1])
        st.plotly_chart(style_fig(fig_a, 360), width="stretch")

    with col_r:
        cat_sum = (
            f_dedup.groupby(["category_std", "category_group"], as_index=False)["aum_cr_all_plans"]
            .sum()
            .sort_values("aum_cr_all_plans", ascending=False)
            .head(12)
            .sort_values("aum_cr_all_plans", ascending=True)
        )
        cat_sum["aum_lakh_cr"] = cat_sum["aum_cr_all_plans"] / 1e5
        fig_c = px.bar(
            cat_sum,
            x="aum_lakh_cr",
            y="category_std",
            orientation="h",
            color="category_group",
            color_discrete_map=ASSET_COLORS,
            title="Top SEBI Categories by Deduped AUM",
            labels={"aum_lakh_cr": "AUM (₹ Lakh Crore)", "category_std": "", "category_group": "Asset Class"},
        )
        st.plotly_chart(style_fig(fig_c, 360), width="stretch")

    # Historical industry AUM growth (2019–2026)
    aum_ts = aum_m.groupby("month_start", as_index=False)["aum_cr"].sum().sort_values("month_start")
    aum_ts["aum_lakh_cr"] = aum_ts["aum_cr"] / 1e5
    fig_g = go.Figure()
    fig_g.add_trace(
        go.Scatter(
            x=aum_ts["month_start"],
            y=aum_ts["aum_lakh_cr"],
            mode="lines",
            fill="tozeroy",
            line=dict(color=TEAL, width=2.4),
            fillcolor="rgba(15, 118, 110, 0.14)",
            name="Industry AUM (₹ Lakh Cr)",
        )
    )
    fig_g.update_layout(title="Indian Mutual Fund Industry AUM Growth (Feb 2019 – Dec 2026)", yaxis_title="₹ Lakh Crore")
    st.plotly_chart(style_fig(fig_g, 330), width="stretch")

    st.subheader("Key Empirical Findings")
    f1, f2, f3 = st.columns(3)
    with f1:
        st.markdown(
            '<div class="note-box"><strong>Concentrated Yet Competitive:</strong> '
            'The top 4 AMCs manage nearly half of industry AUM (SBI, ICICI Pru, HDFC, Nippon India), '
            'yet the overall Herfindahl-Hirschman Index (HHI = 770) indicates a moderately competitive market.</div>',
            unsafe_allow_html=True,
        )
    with f2:
        st.markdown(
            '<div class="note-box"><strong>Direct Plan Cost Edge Is Persistent:</strong> '
            'Across matched active fund families, Direct plans consistently outperform Regular plans '
            'by approximately the TER spread (~1.0%–1.4% p.a. in equity categories) with near-100% win rates.</div>',
            unsafe_allow_html=True,
        )
    with f3:
        st.markdown(
            '<div class="note-box"><strong>Weak Winner Persistence:</strong> '
            'Comparing non-overlapping periods (2019–2022 vs 2023–2026), top-quartile equity funds '
            'show substantial mean reversion—reinforcing the risk of chasing recent winners alone.</div>',
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# Page 2: Fund Performance
# ---------------------------------------------------------------------------
elif page == "Fund Performance":
    st.title("Fund Performance Analytics")
    st.caption(f"Filtered panel: {len(f_metrics)} schemes | Window: {start_dt.date()} to {end_dt.date()}")

    if f_metrics.empty:
        st.warning("No schemes match the current filter selection.")
        st.stop()

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Median 1Y Return", fmt_pct(f_metrics["ret_1y"].median()), f"N = {f_metrics['ret_1y'].notna().sum()}")
    with c2:
        kpi_card("Median 3Y CAGR", fmt_pct(f_metrics["ret_3y"].median()), f"N = {f_metrics['ret_3y'].notna().sum()}")
    with c3:
        kpi_card("Median 5Y CAGR", fmt_pct(f_metrics["ret_5y"].median()), f"N = {f_metrics['ret_5y'].notna().sum()}")
    with c4:
        kpi_card("Median 10Y CAGR", fmt_pct(f_metrics["ret_10y"].median()), f"N = {f_metrics['ret_10y'].notna().sum()}")

    # Multi-fund normalized NAV comparison
    st.subheader("Normalized Growth of ₹100 vs Selected Benchmark")
    opt_df = f_metrics[["scheme_code", "scheme_name", "category_std"]].sort_values("scheme_name")
    label_map = {
        int(r["scheme_code"]): f"{r['scheme_name']} ({r['category_std']})"
        for _, r in opt_df.iterrows()
    }
    defaults = [c for c in [120716, 120684] if c in label_map]
    if not defaults and len(label_map) > 0:
        defaults = list(label_map.keys())[: min(3, len(label_map))]

    chosen_codes = st.multiselect(
        "Select schemes to compare (up to 6)",
        list(label_map.keys()),
        default=defaults,
        max_selections=6,
        format_func=lambda c: label_map[c],
    )

    fig_nav = go.Figure()
    palette = [TEAL, COBALT, AMBER, VIOLET, CRIMSON, "#0284C7"]
    for i, code in enumerate(chosen_codes):
        s = (
            nav[(nav["scheme_code"] == code) & (nav["nav_date"].between(start_dt, end_dt))]
            .sort_values("nav_date")
        )
        if len(s) >= 2:
            norm = s["nav"] / s["nav"].iloc[0] * 100
            fig_nav.add_trace(
                go.Scatter(
                    x=s["nav_date"],
                    y=norm,
                    mode="lines",
                    name=label_map[code][:44],
                    line=dict(color=palette[i % len(palette)], width=2.1),
                )
            )

    b_sub = bench[(bench["benchmark_id"] == sel_bench) & (bench["date"].between(start_dt, end_dt))].sort_values("date")
    if len(b_sub) >= 2:
        b_norm = b_sub["close"] / b_sub["close"].iloc[0] * 100
        fig_nav.add_trace(
            go.Scatter(
                x=b_sub["date"],
                y=b_norm,
                mode="lines",
                name=f"Benchmark: {bench_options[sel_bench]}",
                line=dict(color=NAVY, width=1.9, dash="dash"),
            )
        )
    fig_nav.update_layout(title="Normalized Growth (Base = ₹100 at Selected Start Date)", yaxis_title="Value (₹)")
    st.plotly_chart(style_fig(fig_nav, 420), width="stretch")

    # Rolling returns & Category boxplot
    col_l, col_r = st.columns([1.2, 1.0])
    with col_l:
        st.subheader("Rolling Annualized Returns")
        roll_yrs = st.radio("Rolling Window", [1, 3, 5], index=1, horizontal=True)
        fig_rr = go.Figure()
        for i, code in enumerate(chosen_codes[:4]):
            s = nav[nav["scheme_code"] == code].sort_values("nav_date").set_index("nav_date")["nav"]
            rr = an.compute_rolling_returns(s, roll_yrs) * 100
            rr = rr[(rr.index >= start_dt) & (rr.index <= end_dt)]
            if len(rr) > 0:
                fig_rr.add_trace(
                    go.Scatter(x=rr.index, y=rr.values, mode="lines", name=label_map[code][:32], line=dict(color=palette[i % len(palette)], width=1.8))
                )
        fig_rr.add_hline(y=0, line_dash="dot", line_color=CRIMSON, line_width=1)
        fig_rr.update_layout(title=f"Rolling {roll_yrs}-Year Annualized Returns (%)", yaxis_title="CAGR (%)")
        st.plotly_chart(style_fig(fig_rr, 380), width="stretch")

    with col_r:
        st.subheader("Category 5Y CAGR Distribution")
        bp_df = f_metrics[f_metrics["ret_5y"].notna()].copy()
        bp_df["ret_5y_pct"] = bp_df["ret_5y"] * 100
        if not bp_df.empty:
            cat_ord = bp_df.groupby("category_std")["ret_5y_pct"].median().sort_values().index.tolist()
            fig_bp = px.box(
                bp_df,
                x="ret_5y_pct",
                y="category_std",
                color="category_group",
                color_discrete_map=ASSET_COLORS,
                category_orders={"category_std": cat_ord},
                title="5Y CAGR Spread by Category",
                labels={"ret_5y_pct": "5Y CAGR (%)", "category_std": "", "category_group": "Asset Class"},
            )
            st.plotly_chart(style_fig(fig_bp, 425), width="stretch")
        else:
            st.info("No schemes in the current filter have 5-year history.")

    st.subheader("Trailing Performance Summary Table")
    tbl = f_metrics[
        ["scheme_name", "category_std", "scheme_plan", "obs_years", "ret_1y", "ret_3y", "ret_5y", "ret_10y", "cagr_full", "ter_applicable"]
    ].copy()
    for c in ["ret_1y", "ret_3y", "ret_5y", "ret_10y", "cagr_full"]:
        tbl[c] = (tbl[c] * 100).round(2)
    tbl = tbl.sort_values("ret_5y", ascending=False, na_position="last")
    tbl.columns = ["Scheme", "Category", "Plan", "Years", "1Y %", "3Y %", "5Y %", "10Y %", "Full CAGR %", "TER %"]
    st.dataframe(tbl, width="stretch", hide_index=True, height=360)


# ---------------------------------------------------------------------------
# Page 3: Risk Analytics
# ---------------------------------------------------------------------------
elif page == "Risk Analytics":
    st.title("Risk and Drawdown Analytics")
    st.caption("Sharpe and Sortino ratios are suppressed (N/A) for ultra-low-volatility cash funds (ann. vol < 0.5%).")

    if f_metrics.empty:
        st.warning("No schemes match the current filter selection.")
        st.stop()

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Median Volatility", fmt_pct(f_metrics["ann_vol"].median()), "Annualized std dev")
    with c2:
        med_sh = f_metrics["sharpe_ratio"].median()
        kpi_card("Median Sharpe Ratio", f"{med_sh:.2f}" if pd.notna(med_sh) else "N/A", "Time-varying Rf")
    with c3:
        kpi_card("Median Max Drawdown", fmt_pct(f_metrics["max_drawdown"].median()), "Peak-to-trough")
    with c4:
        kpi_card("Median Daily 95% CVaR", fmt_pct(f_metrics["cvar_95_daily"].median()), "Expected shortfall")

    # Risk-return scatter
    sc = f_metrics.dropna(subset=["ann_vol", "ret_5y"]).copy()
    sc["vol_pct"] = sc["ann_vol"] * 100
    sc["ret_5y_pct"] = sc["ret_5y"] * 100
    sc["size_pt"] = np.clip(np.sqrt(sc["aum_cr_all_plans"].fillna(100)), 6, 40)

    if not sc.empty:
        fig_rr = px.scatter(
            sc,
            x="vol_pct",
            y="ret_5y_pct",
            color="category_group",
            color_discrete_map=ASSET_COLORS,
            size="size_pt",
            hover_name="scheme_name",
            hover_data={"category_std": True, "sharpe_ratio": ":.2f", "max_drawdown": ":.2%", "size_pt": False, "aum_cr_all_plans": ":,.0f"},
            title="Risk-Return Frontier (5Y CAGR vs Annualized Volatility; Bubble = Fund AUM)",
            labels={"vol_pct": "Annualized Volatility (%)", "ret_5y_pct": "5Y CAGR (%)", "category_group": "Asset Class"},
        )
        rf_avg = rf["rf_short_term_pct"].mean()
        fig_rr.add_hline(y=rf_avg, line_dash="dash", line_color=CRIMSON, annotation_text=f"Avg Rf ({rf_avg:.2f}%)")
        st.plotly_chart(style_fig(fig_rr, 460), width="stretch")
    else:
        st.info("Insufficient 5-year observations in current filter for risk-return plot.")

    # Drawdown Curve Explorer
    st.subheader("Underwater Drawdown Explorer")
    dd_opts = {
        int(r["scheme_code"]): f"{r['scheme_name']} ({r['category_std']})"
        for _, r in f_metrics[["scheme_code", "scheme_name", "category_std"]].sort_values("scheme_name").iterrows()
    }
    dd_def = [c for c in [120716] if c in dd_opts] or list(dd_opts.keys())[:2]
    dd_codes = st.multiselect("Select schemes for drawdown curves (up to 4)", list(dd_opts.keys()), default=dd_def, max_selections=4, format_func=lambda c: dd_opts[c])

    fig_dd = go.Figure()
    pal = [COBALT, CRIMSON, AMBER, TEAL]
    for i, code in enumerate(dd_codes):
        s = nav[(nav["scheme_code"] == code) & (nav["nav_date"].between(start_dt, end_dt))].sort_values("nav_date")
        if len(s) >= 2:
            dd = (s["nav"] / s["nav"].cummax() - 1.0) * 100
            fig_dd.add_trace(
                go.Scatter(x=s["nav_date"], y=dd, mode="lines", name=dd_opts[code][:38], line=dict(color=pal[i % len(pal)], width=1.8), fill="tozeroy" if i == 0 else None, fillcolor="rgba(29, 78, 216, 0.08)")
            )
    fig_dd.update_layout(title="Historical Drawdown from Prior Peak (%)", yaxis_title="Drawdown (%)")
    st.plotly_chart(style_fig(fig_dd, 380), width="stretch")

    # Risk & Benchmark-relative table
    st.subheader("Risk, Tail-Risk & Benchmark-Relative Metrics")
    rtbl = f_metrics[
        ["scheme_name", "category_std", "ann_vol", "max_drawdown", "recovery_days", "sharpe_ratio", "sortino_ratio", "calmar_ratio", "var_95_daily", "cvar_95_daily", "beta", "jensen_alpha", "information_ratio"]
    ].copy()
    for c in ["ann_vol", "max_drawdown", "var_95_daily", "cvar_95_daily", "jensen_alpha"]:
        rtbl[c] = (rtbl[c] * 100).round(2)
    for c in ["sharpe_ratio", "sortino_ratio", "calmar_ratio", "beta", "information_ratio"]:
        rtbl[c] = rtbl[c].round(2)
    rtbl.columns = ["Scheme", "Category", "Vol %", "Max DD %", "Recovery Days", "Sharpe", "Sortino", "Calmar", "VaR 95% %", "CVaR 95% %", "Beta", "Alpha %", "Info Ratio"]
    st.dataframe(rtbl.sort_values("Sharpe", ascending=False, na_position="last"), width="stretch", hide_index=True, height=360)


# ---------------------------------------------------------------------------
# Page 4: Cost and AMC Analytics
# ---------------------------------------------------------------------------
elif page == "Cost and AMC Analytics":
    st.title("Cost, Expense Ratio, and AMC Analytics")
    st.caption("All AUM figures use fund_dedup_flag = True to prevent double-counting across plan variants.")

    ter_paired = f_dedup[f_dedup["ter_direct"].notna() & f_dedup["ter_regular"].notna() & (f_dedup["ter_regular"] >= f_dedup["ter_direct"])].copy()
    ter_paired["ter_spread"] = ter_paired["ter_regular"] - ter_paired["ter_direct"]

    amc_agg = f_dedup.groupby("amc", as_index=False).agg(unique_funds=("amfi_ssd_fund_id", "count"), aum_cr=("aum_cr_all_plans", "sum")).sort_values("aum_cr", ascending=False)
    hhi = an.market_hhi(amc_agg["aum_cr"]) if not amc_agg.empty else np.nan

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Median Direct TER", f"{ter_paired['ter_direct'].median():.2f}%" if not ter_paired.empty else "N/A", f"N = {len(ter_paired):,} pairs")
    with c2:
        kpi_card("Median Regular TER", f"{ter_paired['ter_regular'].median():.2f}%" if not ter_paired.empty else "N/A", "Includes distribution trail")
    with c3:
        kpi_card("Median TER Spread", f"{ter_paired['ter_spread'].median():.2f}%" if not ter_paired.empty else "N/A", "Regular minus Direct")
    with c4:
        kpi_card("Market HHI (Filtered)", f"{hhi:.1f}" if pd.notna(hhi) else "N/A", "0–10,000 scale (<1,500 competitive)")

    col_l, col_r = st.columns(2)
    with col_l:
        top12 = amc_agg.head(12).copy()
        top12["aum_lakh_cr"] = top12["aum_cr"] / 1e5
        top12["short_amc"] = top12["amc"].str.replace(" Mutual Fund", "", regex=False)
        fig_amc = px.bar(
            top12.sort_values("aum_lakh_cr", ascending=True),
            x="aum_lakh_cr",
            y="short_amc",
            orientation="h",
            title="Top AMCs by Deduped AUM",
            labels={"aum_lakh_cr": "AUM (₹ Lakh Crore)", "short_amc": ""},
            color_discrete_sequence=[COBALT],
        )
        st.plotly_chart(style_fig(fig_amc, 420), width="stretch")

    with col_r:
        top_cats = ter_paired["category_std"].value_counts().head(12).index
        t_cat = ter_paired[ter_paired["category_std"].isin(top_cats)].groupby("category_std", as_index=False)[["ter_direct", "ter_regular"]].median().sort_values("ter_regular", ascending=True)
        fig_ter = go.Figure()
        fig_ter.add_trace(go.Bar(y=t_cat["category_std"], x=t_cat["ter_direct"], orientation="h", name="Direct Plan", marker_color=COBALT))
        fig_ter.add_trace(go.Bar(y=t_cat["category_std"], x=t_cat["ter_regular"], orientation="h", name="Regular Plan", marker_color=AMBER))
        fig_ter.update_layout(barmode="group", title="Median TER: Direct vs Regular by Category", xaxis_title="TER (% p.a.)")
        st.plotly_chart(style_fig(fig_ter, 420), width="stretch")

    # Realized Direct vs Regular 5Y CAGR gap scatter
    st.subheader("Matched Direct vs Regular Plan Advantage & Cost-Return Relationship")
    cl, cr = st.columns(2)
    with cl:
        d_p = metrics[metrics["scheme_plan"] == "Direct"][["amfi_ssd_fund_id", "fund_name_clean", "category_group", "ret_5y", "ter_direct", "ter_regular"]]
        r_p = metrics[metrics["scheme_plan"] == "Regular"][["amfi_ssd_fund_id", "ret_5y"]]
        mp = d_p.merge(r_p, on="amfi_ssd_fund_id", suffixes=("_d", "_r")).dropna()
        mp["ret_gap_pp"] = (mp["ret_5y_d"] - mp["ret_5y_r"]) * 100
        mp["ter_gap_pp"] = mp["ter_regular"] - mp["ter_direct"]
        mp = mp[mp["category_group"].isin(sel_groups)]
        if not mp.empty:
            fig_mp = px.scatter(
                mp, x="ter_gap_pp", y="ret_gap_pp", color="category_group",
                color_discrete_map=ASSET_COLORS, hover_name="fund_name_clean",
                title="TER Spread vs Realized 5Y CAGR Gap",
                labels={"ter_gap_pp": "Regular - Direct TER (%)", "ret_gap_pp": "Direct - Regular 5Y CAGR (%)"},
            )
            mx = max(mp["ter_gap_pp"].max(), mp["ret_gap_pp"].max())
            fig_mp.add_shape(type="line", x0=0, y0=0, x1=mx, y1=mx, line=dict(color=NAVY, dash="dash"))
            st.plotly_chart(style_fig(fig_mp, 380), width="stretch")
    with cr:
        tp = f_metrics.dropna(subset=["ter_applicable", "ret_5y"]).copy()
        tp["ret_5y_pct"] = tp["ret_5y"] * 100
        if len(tp) >= 5:
            fig_cp = px.scatter(
                tp, x="ter_applicable", y="ret_5y_pct", color="category_group",
                color_discrete_map=ASSET_COLORS, hover_name="scheme_name",
                title="Applicable TER vs 5Y CAGR (Association, Not Causation)",
                labels={"ter_applicable": "Applicable TER (% p.a.)", "ret_5y_pct": "5Y CAGR (%)"},
            )
            st.plotly_chart(style_fig(fig_cp, 380), width="stretch")


# ---------------------------------------------------------------------------
# Page 5: SIP and Lump-Sum Simulator
# ---------------------------------------------------------------------------
elif page == "SIP and Lump-Sum Simulator":
    st.title("Historical SIP vs Lump-Sum Simulator")
    st.caption("Uses actual observed AMFI daily NAVs. No synthetic interpolation or future return projections.")

    sim_opts = {
        int(r["scheme_code"]): f"{r['scheme_name']} ({r['category_std']})"
        for _, r in metrics[["scheme_code", "scheme_name", "category_std"]].sort_values("scheme_name").iterrows()
    }
    def_idx = list(sim_opts.keys()).index(120716) if 120716 in sim_opts else 0

    sc1, sc2, sc3, sc4 = st.columns([2.2, 1, 1, 1])
    with sc1:
        sim_code = st.selectbox("Select Scheme", list(sim_opts.keys()), index=def_idx, format_func=lambda c: sim_opts[c])
    with sc2:
        sip_amt = st.number_input("Monthly SIP (₹)", min_value=500, max_value=500000, value=10000, step=1000)
    with sc3:
        sip_day = st.slider("SIP Day of Month", 1, 28, 1)
    with sc4:
        horizon_yrs = st.selectbox("Horizon", [1, 3, 5, 7, 10], index=2)

    s_nav = nav[nav["scheme_code"] == sim_code][["nav_date", "nav"]].sort_values("nav_date")
    if s_nav.empty:
        st.error("No NAV data available for this scheme.")
        st.stop()

    max_avail = s_nav["nav_date"].max()
    min_avail = s_nav["nav_date"].min()
    default_start = max(min_avail, max_avail - pd.DateOffset(years=horizon_yrs)).date()
    sim_start = st.date_input("Simulation Start Date", value=default_start, min_value=min_avail.date(), max_value=(max_avail - pd.Timedelta(days=60)).date())

    res = an.simulate_sip_and_lumpsum(s_nav, start_date=sim_start, end_date=max_avail, monthly_sip=float(sip_amt), sip_day=int(sip_day))
    if "error" in res:
        st.warning(res["error"])
        st.stop()

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Total Invested", f"₹{res['total_invested']:,.0f}", f"{res['installments']} monthly installments")
    with k2:
        kpi_card("SIP Final Value", f"₹{res['sip_final_value']:,.0f}", f"Gain: ₹{res['sip_abs_gain']:,.0f} ({res['sip_abs_return_pct']:.1f}%)")
    with k3:
        kpi_card("SIP XIRR", fmt_pct(res["sip_xirr"]), f"{res['years']:.2f} years actual span")
    with k4:
        kpi_card("Equivalent Lump Sum", f"₹{res['lumpsum_final_value']:,.0f}", f"CAGR: {fmt_pct(res['lumpsum_cagr'])}")

    curve = res["curve"]
    fig_s = go.Figure()
    fig_s.add_trace(go.Scatter(x=curve["date"], y=curve["sip_value"], mode="lines", name="Monthly SIP Value", line=dict(color=COBALT, width=2.3)))
    fig_s.add_trace(go.Scatter(x=curve["date"], y=curve["lumpsum_value"], mode="lines", name="Equivalent Lump Sum Value", line=dict(color=TEAL, width=2.1)))
    fig_s.add_trace(go.Scatter(x=curve["date"], y=curve["invested_capital"], mode="lines", name="Cumulative Capital Invested", line=dict(color=SLATE, width=1.6, dash="dash")))
    fig_s.update_layout(title=f"Historical Value Curve — {sim_opts[sim_code][:60]}", yaxis_title="Portfolio Value (₹)")
    st.plotly_chart(style_fig(fig_s, 430), width="stretch")

    st.markdown(
        '<div class="note-box"><strong>Timing Assumption:</strong> Monthly SIP trades execute on the first observed AMFI NAV date on or after the selected calendar day each month. '
        'The equivalent lump sum deploys the exact same total capital on the first SIP trade date. Historical outcomes are not forecasts of future returns.</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Page 6: Fund Comparison & Category-Relative Scoring
# ---------------------------------------------------------------------------
elif page == "Fund Comparison":
    st.title("Category-Relative Fund Comparison & Scoring")
    st.caption("Transparent percentile-rank scoring strictly within the same SEBI category. Not a buy/sell recommendation.")

    with st.expander("Adjust Scoring Weights (Re-normalized automatically)", expanded=False):
        wc1, wc2, wc3, wc4, wc5, wc6 = st.columns(6)
        w_ret = wc1.slider("Return (5Y/3Y)", 0, 50, 25)
        w_sh = wc2.slider("Sharpe Ratio", 0, 50, 25)
        w_dd = wc3.slider("Max Drawdown", 0, 50, 15)
        w_vol = wc4.slider("Low Volatility", 0, 50, 10)
        w_ter = wc5.slider("Low TER", 0, 50, 15)
        w_con = wc6.slider("Consistency", 0, 50, 10)
        custom_weights = {
            "ret_score": w_ret, "sharpe_score": w_sh, "drawdown_score": w_dd,
            "volatility_score": w_vol, "expense_score": w_ter, "consistency_score": w_con,
        }
        if sum(custom_weights.values()) == 0:
            custom_weights = an.DEFAULT_SCORE_WEIGHTS

    score_plan = "Direct" if plan_choice == "Both" else plan_choice
    scored_df = an.compute_category_scores(metrics, weights=custom_weights, plan_filter=score_plan)

    cat_choices = sorted(scored_df[scored_df["category_peers"] >= 3]["category_std"].dropna().unique().tolist())
    def_cat = "Flexi Cap" if "Flexi Cap" in cat_choices else (cat_choices[0] if cat_choices else None)
    if def_cat is None:
        st.info("No categories have at least 3 peers for scoring.")
        st.stop()

    sel_score_cat = st.selectbox("Select SEBI Category for Peer Ranking", cat_choices, index=cat_choices.index(def_cat))
    peer_df = scored_df[scored_df["category_std"] == sel_score_cat].sort_values("composite_score", ascending=False).copy()

    disp = peer_df[
        ["category_rank", "fund_name_clean", "composite_score", "score_ret_basis", "ret_3y", "ret_5y", "ann_vol", "max_drawdown", "sharpe_ratio", "ter_applicable", "aum_cr_all_plans"]
    ].copy()
    for c in ["ret_3y", "ret_5y", "ann_vol", "max_drawdown"]:
        disp[c] = (disp[c] * 100).round(2)
    disp["composite_score"] = disp["composite_score"].round(1)
    disp["sharpe_ratio"] = disp["sharpe_ratio"].round(2)
    disp["aum_cr_all_plans"] = disp["aum_cr_all_plans"].round(0)
    disp.columns = ["Rank", "Fund Name", "Score (0–100)", "Ret Basis", "3Y %", "5Y %", "Vol %", "Max DD %", "Sharpe", "TER %", "AUM (₹ Cr)"]
    st.dataframe(disp, width="stretch", hide_index=True, height=380)

    # Bar chart of top peers
    top_p = peer_df.dropna(subset=["composite_score"]).head(10).sort_values("composite_score", ascending=True)
    if not top_p.empty:
        fig_sc = px.bar(
            top_p,
            x="composite_score",
            y="fund_name_clean",
            orientation="h",
            text=top_p["composite_score"].map(lambda v: f"{v:.1f}"),
            color="composite_score",
            color_continuous_scale=["#99F6E4", TEAL, NAVY],
            title=f"Top {len(top_p)} {sel_score_cat} ({score_plan}) Funds — Category-Relative Score",
            labels={"composite_score": "Composite Score (0–100)", "fund_name_clean": ""},
        )
        fig_sc.update_traces(textposition="outside")
        fig_sc.update_layout(coloraxis_showscale=False, xaxis_range=[0, 108])
        st.plotly_chart(style_fig(fig_sc, 400), width="stretch")
