-- Indian Mutual Fund — Advanced Data Analysis
-- DuckDB SQL Analysis Queries (executed against data/cleaned/*.parquet)
-- Note: Scheme-level AUM queries ALWAYS filter fund_dedup_flag = TRUE
-- to prevent double-counting AUM across Direct, Regular, and IDCW plan variants.

-- 1. Market Overview & Composition by Asset Class (Deduped AUM)
WITH dedup_funds AS (
    SELECT
        amfi_ssd_fund_id,
        amc,
        category_group,
        category_std,
        is_active,
        aum_cr_all_plans
    FROM schemes_master
    WHERE fund_dedup_flag = TRUE
      AND aum_cr_all_plans IS NOT NULL
)
SELECT
    category_group,
    COUNT(*) AS unique_funds,
    COUNT(*) FILTER (WHERE is_active) AS active_funds,
    ROUND(SUM(aum_cr_all_plans), 2) AS total_aum_cr,
    ROUND(100.0 * SUM(aum_cr_all_plans) / SUM(SUM(aum_cr_all_plans)) OVER (), 2) AS aum_share_pct,
    ROUND(MEDIAN(aum_cr_all_plans), 2) AS median_fund_aum_cr,
    ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY aum_cr_all_plans), 2) AS p90_fund_aum_cr
FROM dedup_funds
GROUP BY category_group
ORDER BY total_aum_cr DESC;


-- 2. AMC Market Concentration, Ranking & HHI Index (Deduped AUM)
WITH amc_aum AS (
    SELECT
        amc,
        COUNT(*) AS unique_funds,
        SUM(aum_cr_all_plans) AS amc_aum_cr
    FROM schemes_master
    WHERE fund_dedup_flag = TRUE
      AND aum_cr_all_plans > 0
      AND amc IS NOT NULL
    GROUP BY amc
),
with_share AS (
    SELECT
        amc,
        unique_funds,
        amc_aum_cr,
        100.0 * amc_aum_cr / SUM(amc_aum_cr) OVER () AS share_pct,
        ROW_NUMBER() OVER (ORDER BY amc_aum_cr DESC) AS amc_rank
    FROM amc_aum
),
ranked AS (
    SELECT
        amc_rank,
        amc,
        unique_funds,
        amc_aum_cr,
        share_pct,
        SUM(share_pct) OVER (ORDER BY amc_rank ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cum_share_pct,
        SUM(share_pct * share_pct) OVER () AS industry_hhi
    FROM with_share
)
SELECT
    amc_rank,
    amc,
    unique_funds,
    ROUND(amc_aum_cr, 2) AS amc_aum_cr,
    ROUND(share_pct, 2) AS market_share_pct,
    ROUND(cum_share_pct, 2) AS cumulative_share_pct,
    ROUND(industry_hhi, 1) AS industry_hhi
FROM ranked
WHERE amc_rank <= 15
ORDER BY amc_rank;


-- 3. Direct vs Regular TER Spread by Core Category (Paired Active Schemes)
WITH active_growth AS (
    SELECT
        category_group,
        category_std,
        fund_dedup_flag,
        ter_direct,
        ter_regular,
        (ter_regular - ter_direct) AS ter_spread_pct,
        management_style
    FROM schemes_master
    WHERE is_active = TRUE
      AND fund_dedup_flag = TRUE
      AND ter_direct IS NOT NULL
      AND ter_regular IS NOT NULL
      AND ter_regular >= ter_direct
)
SELECT
    category_group,
    category_std,
    COUNT(*) AS fund_count,
    ROUND(MEDIAN(ter_direct), 3) AS median_direct_ter_pct,
    ROUND(MEDIAN(ter_regular), 3) AS median_regular_ter_pct,
    ROUND(AVG(ter_spread_pct), 3) AS avg_spread_pct,
    ROUND(MEDIAN(ter_spread_pct), 3) AS median_spread_pct,
    ROUND(PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY ter_spread_pct), 3) AS p25_spread_pct,
    ROUND(PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY ter_spread_pct), 3) AS p75_spread_pct
FROM active_growth
GROUP BY category_group, category_std
HAVING COUNT(*) >= 10
ORDER BY median_spread_pct DESC
LIMIT 20;


-- 4. Calendar-Year Returns & Period-over-Period Change (Window Functions: LAG & LEAD)
WITH year_end_nav AS (
    SELECT
        n.scheme_code,
        p.fund_name_clean,
        p.category_std,
        p.scheme_plan,
        EXTRACT(YEAR FROM n.nav_date) AS cal_year,
        n.nav_date,
        n.nav,
        ROW_NUMBER() OVER (
            PARTITION BY n.scheme_code, EXTRACT(YEAR FROM n.nav_date)
            ORDER BY n.nav_date DESC
        ) AS rn
    FROM nav_daily n
    JOIN panel_schemes p ON n.scheme_code = p.scheme_code
    WHERE p.scheme_plan = 'Direct'
      AND p.category_std IN ('Large Cap', 'Mid Cap', 'Small Cap', 'Flexi Cap', 'ELSS', 'Index Funds')
),
annual_px AS (
    SELECT
        scheme_code,
        fund_name_clean,
        category_std,
        cal_year,
        nav AS year_end_nav,
        LAG(nav) OVER (PARTITION BY scheme_code ORDER BY cal_year) AS prev_year_nav,
        LEAD(nav) OVER (PARTITION BY scheme_code ORDER BY cal_year) AS next_year_nav
    FROM year_end_nav
    WHERE rn = 1
),
annual_ret AS (
    SELECT
        category_std,
        cal_year,
        scheme_code,
        (year_end_nav / prev_year_nav - 1.0) * 100.0 AS annual_return_pct
    FROM annual_px
    WHERE prev_year_nav IS NOT NULL
      AND cal_year BETWEEN 2018 AND 2026
)
SELECT
    cal_year,
    ROUND(AVG(CASE WHEN category_std = 'Large Cap' THEN annual_return_pct END), 2) AS large_cap_avg_pct,
    ROUND(AVG(CASE WHEN category_std = 'Mid Cap' THEN annual_return_pct END), 2) AS mid_cap_avg_pct,
    ROUND(AVG(CASE WHEN category_std = 'Small Cap' THEN annual_return_pct END), 2) AS small_cap_avg_pct,
    ROUND(AVG(CASE WHEN category_std = 'Flexi Cap' THEN annual_return_pct END), 2) AS flexi_cap_avg_pct,
    ROUND(AVG(CASE WHEN category_std = 'ELSS' THEN annual_return_pct END), 2) AS elss_avg_pct,
    ROUND(AVG(CASE WHEN category_std = 'Index Funds' THEN annual_return_pct END), 2) AS index_funds_avg_pct
FROM annual_ret
GROUP BY cal_year
ORDER BY cal_year;


-- 5. Matched Direct vs Regular Plan Realized 5-Year CAGR Check (Cross-check vs Python)
WITH scheme_span AS (
    SELECT
        n.scheme_code,
        MIN(n.nav_date) AS first_date,
        MAX(n.nav_date) AS last_date,
        ARG_MIN(n.nav, n.nav_date) AS first_nav,
        ARG_MAX(n.nav, n.nav_date) AS last_nav,
        COUNT(*) AS obs_days
    FROM nav_daily n
    GROUP BY n.scheme_code
),
paired AS (
    SELECT
        p.amfi_ssd_fund_id,
        p.category_std,
        p.fund_name_clean,
        MAX(CASE WHEN p.scheme_plan = 'Direct' THEN
            POWER(s.last_nav / s.first_nav, 365.25 / NULLIF(DATEDIFF('day', s.first_date, s.last_date), 0)) - 1.0
        END) * 100.0 AS direct_cagr_pct,
        MAX(CASE WHEN p.scheme_plan = 'Regular' THEN
            POWER(s.last_nav / s.first_nav, 365.25 / NULLIF(DATEDIFF('day', s.first_date, s.last_date), 0)) - 1.0
        END) * 100.0 AS regular_cagr_pct,
        MAX(CASE WHEN p.scheme_plan = 'Direct' THEN s.obs_days END) AS direct_obs,
        MAX(CASE WHEN p.scheme_plan = 'Regular' THEN s.obs_days END) AS regular_obs
    FROM panel_schemes p
    JOIN scheme_span s ON p.scheme_code = s.scheme_code
    WHERE DATEDIFF('day', s.first_date, s.last_date) >= 1800
    GROUP BY p.amfi_ssd_fund_id, p.category_std, p.fund_name_clean
)
SELECT
    category_std,
    COUNT(*) AS matched_pairs,
    ROUND(AVG(direct_cagr_pct), 2) AS avg_direct_cagr_pct,
    ROUND(AVG(regular_cagr_pct), 2) AS avg_regular_cagr_pct,
    ROUND(AVG(direct_cagr_pct - regular_cagr_pct), 3) AS avg_outperf_pct,
    SUM(CASE WHEN direct_cagr_pct > regular_cagr_pct THEN 1 ELSE 0 END) AS direct_wins
FROM paired
WHERE direct_cagr_pct IS NOT NULL
  AND regular_cagr_pct IS NOT NULL
  AND ABS(direct_obs - regular_obs) <= 30
GROUP BY category_std
ORDER BY avg_outperf_pct DESC;


-- 6. Rolling 20-Day & 252-Day Annualized Volatility for UTI Nifty 50 Index Direct (120716)
WITH daily_ret AS (
    SELECT
        nav_date,
        nav,
        (nav / LAG(nav) OVER (ORDER BY nav_date) - 1.0) AS ret
    FROM nav_daily
    WHERE scheme_code = 120716
),
rolling AS (
    SELECT
        nav_date,
        nav,
        ret,
        AVG(ret) OVER (ORDER BY nav_date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) * 252.0 * 100.0 AS roll_252d_ann_ret_pct,
        STDDEV_SAMP(ret) OVER (ORDER BY nav_date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) * SQRT(252.0) * 100.0 AS roll_252d_vol_pct,
        MAX(nav) OVER (ORDER BY nav_date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_peak
    FROM daily_ret
    WHERE ret IS NOT NULL
)
SELECT
    EXTRACT(YEAR FROM nav_date) AS year,
    ROUND(AVG(roll_252d_vol_pct), 2) AS avg_roll_vol_pct,
    ROUND(MAX(roll_252d_vol_pct), 2) AS peak_roll_vol_pct,
    ROUND(MIN((nav / running_peak - 1.0) * 100.0), 2) AS max_drawdown_pct
FROM rolling
GROUP BY EXTRACT(YEAR FROM nav_date)
ORDER BY year;


-- 7. Industry AUM Growth & YoY Expansion (Month-End Panel, 2019-2026)
WITH monthly_tot AS (
    SELECT
        month_start,
        COUNT(DISTINCT amfi_ssd_fund_id) AS reported_funds,
        SUM(aum_cr) AS industry_aum_cr
    FROM aum_monthly
    GROUP BY month_start
),
with_yoy AS (
    SELECT
        month_start,
        reported_funds,
        industry_aum_cr,
        LAG(industry_aum_cr, 12) OVER (ORDER BY month_start) AS aum_12m_ago_cr
    FROM monthly_tot
)
SELECT
    month_start,
    reported_funds,
    ROUND(industry_aum_cr / 100000.0, 2) AS industry_aum_lakh_cr,
    ROUND((industry_aum_cr / NULLIF(aum_12m_ago_cr, 0) - 1.0) * 100.0, 2) AS yoy_growth_pct
FROM with_yoy
WHERE EXTRACT(MONTH FROM month_start) = 12
   OR month_start = (SELECT MAX(month_start) FROM monthly_tot)
ORDER BY month_start;


-- 8. Performance Quartile Persistence (Non-overlapping 2019-2022 vs 2023-2026)
WITH p1 AS (
    SELECT
        n.scheme_code,
        p.category_std,
        ARG_MIN(n.nav, n.nav_date) AS start_nav,
        ARG_MAX(n.nav, n.nav_date) AS end_nav,
        COUNT(*) AS obs
    FROM nav_daily n
    JOIN panel_schemes p ON n.scheme_code = p.scheme_code
    WHERE p.scheme_plan = 'Direct'
      AND p.category_group = 'Equity'
      AND n.nav_date BETWEEN '2019-01-01' AND '2022-12-31'
    GROUP BY n.scheme_code, p.category_std
    HAVING COUNT(*) >= 900
),
p2 AS (
    SELECT
        n.scheme_code,
        ARG_MIN(n.nav, n.nav_date) AS start_nav,
        ARG_MAX(n.nav, n.nav_date) AS end_nav,
        COUNT(*) AS obs
    FROM nav_daily n
    WHERE n.nav_date BETWEEN '2023-01-01' AND '2026-12-24'
    GROUP BY n.scheme_code
    HAVING COUNT(*) >= 900
),
ranked AS (
    SELECT
        p1.category_std,
        p1.scheme_code,
        (p1.end_nav / p1.start_nav - 1.0) * 100.0 AS ret_p1_pct,
        (p2.end_nav / p2.start_nav - 1.0) * 100.0 AS ret_p2_pct,
        NTILE(4) OVER (PARTITION BY p1.category_std ORDER BY (p1.end_nav / p1.start_nav) DESC) AS p1_quartile,
        NTILE(4) OVER (PARTITION BY p1.category_std ORDER BY (p2.end_nav / p2.start_nav) DESC) AS p2_quartile
    FROM p1
    JOIN p2 ON p1.scheme_code = p2.scheme_code
)
SELECT
    p1_quartile,
    COUNT(*) AS n_funds,
    ROUND(AVG(ret_p1_pct), 2) AS avg_p1_2019_2022_pct,
    ROUND(AVG(ret_p2_pct), 2) AS avg_p2_2023_2026_pct,
    ROUND(100.0 * SUM(CASE WHEN p2_quartile = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_remained_top_quartile,
    ROUND(100.0 * SUM(CASE WHEN p2_quartile <= 2 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_remained_above_median
FROM ranked
GROUP BY p1_quartile
ORDER BY p1_quartile;


-- 9. Category-Relative Top Schemes by Raw Risk-Adjusted Proxy (Full Span, Direct)
WITH stats AS (
    SELECT
        n.scheme_code,
        COUNT(*) AS obs_days,
        MIN(n.nav_date) AS first_dt,
        MAX(n.nav_date) AS last_dt,
        ARG_MIN(n.nav, n.nav_date) AS first_nav,
        ARG_MAX(n.nav, n.nav_date) AS last_nav
    FROM nav_daily n
    GROUP BY n.scheme_code
),
daily_r AS (
    SELECT
        scheme_code,
        (nav / LAG(nav) OVER (PARTITION BY scheme_code ORDER BY nav_date) - 1.0) AS ret
    FROM nav_daily
),
vol AS (
    SELECT
        scheme_code,
        STDDEV_SAMP(ret) * SQRT(252.0) * 100.0 AS ann_vol_pct
    FROM daily_r
    WHERE ret IS NOT NULL
    GROUP BY scheme_code
),
summary AS (
    SELECT
        p.category_std,
        p.fund_name_clean,
        p.ter_direct,
        p.aum_cr_all_plans,
        (POWER(s.last_nav / s.first_nav, 365.25 / DATEDIFF('day', s.first_dt, s.last_dt)) - 1.0) * 100.0 AS cagr_pct,
        v.ann_vol_pct,
        PERCENT_RANK() OVER (
            PARTITION BY p.category_std
            ORDER BY (POWER(s.last_nav / s.first_nav, 365.25 / DATEDIFF('day', s.first_dt, s.last_dt)) - 1.0)
        ) AS cagr_pct_rank
    FROM panel_schemes p
    JOIN stats s ON p.scheme_code = s.scheme_code
    JOIN vol v ON p.scheme_code = v.scheme_code
    WHERE p.scheme_plan = 'Direct'
      AND s.obs_days >= 1200
      AND p.category_std IN ('Large Cap', 'Mid Cap', 'Small Cap', 'Flexi Cap', 'ELSS')
)
SELECT
    category_std,
    fund_name_clean,
    ROUND(cagr_pct, 2) AS cagr_pct,
    ROUND(ann_vol_pct, 2) AS ann_vol_pct,
    ROUND(ter_direct, 2) AS ter_pct,
    ROUND(aum_cr_all_plans, 0) AS aum_cr,
    ROUND(cagr_pct_rank * 100.0, 1) AS cat_percentile
FROM summary
WHERE cagr_pct_rank >= 0.85
ORDER BY category_std, cagr_pct DESC;


-- 10. AUM Size Quartile vs Subsequent Return (Avoids Look-Ahead Bias Using Jan 2021 AUM)
WITH start_aum AS (
    SELECT
        amfi_ssd_fund_id,
        aum_cr AS aum_start_cr
    FROM aum_monthly
    WHERE month_start = DATE '2021-01-01'
),
fwd_ret AS (
    SELECT
        p.amfi_ssd_fund_id,
        p.category_group,
        ARG_MIN(n.nav, n.nav_date) AS nav_start,
        ARG_MAX(n.nav, n.nav_date) AS nav_end,
        DATEDIFF('day', MIN(n.nav_date), MAX(n.nav_date)) AS span_days
    FROM nav_daily n
    JOIN panel_schemes p ON n.scheme_code = p.scheme_code
    WHERE p.scheme_plan = 'Direct'
      AND p.category_group = 'Equity'
      AND n.nav_date BETWEEN '2021-01-01' AND '2026-12-24'
    GROUP BY p.amfi_ssd_fund_id, p.category_group
    HAVING COUNT(*) >= 1200
),
joined AS (
    SELECT
        f.amfi_ssd_fund_id,
        a.aum_start_cr,
        (POWER(f.nav_end / f.nav_start, 365.25 / f.span_days) - 1.0) * 100.0 AS fwd_cagr_pct,
        NTILE(4) OVER (ORDER BY a.aum_start_cr) AS size_quartile
    FROM fwd_ret f
    JOIN start_aum a ON f.amfi_ssd_fund_id = a.amfi_ssd_fund_id
)
SELECT
    size_quartile,
    COUNT(*) AS n_funds,
    ROUND(MIN(aum_start_cr), 1) AS min_jan2021_aum_cr,
    ROUND(MAX(aum_start_cr), 1) AS max_jan2021_aum_cr,
    ROUND(AVG(fwd_cagr_pct), 2) AS avg_fwd_cagr_pct,
    ROUND(MEDIAN(fwd_cagr_pct), 2) AS median_fwd_cagr_pct
FROM joined
GROUP BY size_quartile
ORDER BY size_quartile;
