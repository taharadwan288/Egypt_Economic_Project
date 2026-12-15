"""Specification of the mart_annual_panel extension + SQL generator.

The original 73 columns of mart_annual_panel (analytics.mart_annual_panel_v0_backup) are kept unchanged.
NEW columns are appended. Each 'series' column is ONE published ANNUAL value selected by explicit filters
(no averaging of monthly/quarterly data is needed because every source publishes an annual value);
'derived' columns are computed from those with the formula given here (documented in the data dictionary).
"""
from __future__ import annotations

# name, indicator, source, filters(dict of vw_Observations column -> value), description
S = []


def s(name, ind, src, desc, **flt):
    S.append((name, ind, src, flt, desc))


T15 = dict(Gender_Code="T", Age_Group_Code="AGE_YTHADULT_YGE15")
# ---- Pillar 1: prices & wages
s("wage_avg_monthly_lfs_egp", "ILO_EAR_EMTA_SEX_NB", "ILOSTAT_LFS", "Average monthly earnings of employees, EGP (CAPMAS LFS via ILO)", Gender_Code="T")
s("wage_avg_monthly_lfs_male_egp", "ILO_EAR_EMTA_SEX_NB", "ILOSTAT_LFS", "Average monthly earnings, male employees, EGP", Gender_Code="M")
s("wage_avg_monthly_lfs_female_egp", "ILO_EAR_EMTA_SEX_NB", "ILOSTAT_LFS", "Average monthly earnings, female employees, EGP", Gender_Code="F")
s("wage_median_monthly_lfs_egp", "ILO_EAR_EMTM_SEX_NB", "ILOSTAT_LFS", "Median monthly earnings of employees, EGP", Gender_Code="T")
s("wage_avg_monthly_public_lfs_egp", "ILO_EAR_PMTA_SEX_NB", "ILOSTAT_LFS", "Average monthly earnings, public-sector employees, EGP", Gender_Code="T")
s("wage_avg_monthly_urban_lfs_egp", "ILO_EAR_EMTA_SEX_GEO_NB", "ILOSTAT_LFS", "Average monthly earnings, urban employees, EGP", Gender_Code="T", Urban_Rural_Code="U")
s("wage_avg_monthly_rural_lfs_egp", "ILO_EAR_EMTA_SEX_GEO_NB", "ILOSTAT_LFS", "Average monthly earnings, rural employees, EGP", Gender_Code="T", Urban_Rural_Code="R")
s("wage_avg_monthly_ewh_egp", "ILO_EAR_EMTA_SEX_ECO_NB", "ILOSTAT_EWH", "Average monthly earnings, establishment bulletin (CAPMAS EWH), EGP - 2000-2007 only",
  Gender_Code="T", Sector_Code="ECO_SECTOR_TOTAL")
s("minimum_wage_monthly_egp", "ILO_EAR_INEE_NOC_NB", "ILOSTAT_ADM", "Statutory monthly minimum wage in force, EGP (ILO; years without a published value stay NULL)")
s("low_pay_rate_pct", "ILO_EAR_XTLP_SEX_RT", "ILOSTAT_LFS", "Low-pay rate: employees earning < 2/3 of median hourly earnings, %", Gender_Code="T")
for code, nm in [("CP00", "all_items"), ("CP01", "food"), ("CP03", "clothing"), ("CP04", "housing"), ("CP06", "health"),
                 ("CP07", "transport"), ("CP10", "education")]:
    s(f"cpi_{nm}_index_2018", "IMF_CPI_IX", "IMF_CPI", f"CPI {nm.replace('_', ' ')} (COICOP {code}), annual average index 2018=100 (IMF)", Expenditure_Code=code)
s("usd_egp_avg_imf", "IMF_ER_PA_RT", "IMF_ER", "EGP per USD, annual average (IMF / CBE)", Currency_Code="USD")
s("usd_egp_eop_imf", "IMF_ER_EOP_RT", "IMF_ER", "EGP per USD, end of year (IMF / CBE)", Currency_Code="USD")
s("eur_egp_avg_imf", "IMF_ER_PA_RT", "IMF_ER", "EGP per EUR, annual average (IMF / CBE)", Currency_Code="EUR")
s("deposit_rate_pct", "IMF_IR_MFS135", "IMF_MFS_IR", "Bank deposit rate, % p.a. (IMF MFS, annual)")
s("lending_rate_pct", "IMF_IR_MFS162", "IMF_MFS_IR", "Bank lending rate, % p.a. (IMF MFS, annual)")
s("policy_rate_pct", "IMF_IR_MFS166", "IMF_MFS_IR", "Monetary-policy-related rate, % p.a. (IMF MFS, annual; 2016+)")
s("discount_rate_pct", "IMF_IR_DISR", "IMF_MFS_IR", "CBE discount rate, % p.a. (IMF MFS, annual)")
s("tbill_rate_pct", "IMF_IR_GSTBILY", "IMF_MFS_IR", "Treasury bill yield, % p.a. (IMF MFS, annual)")
# ---- Pillar 2: labour market (national LFS)
s("unemployment_lfs_pct", "ILO_UNE_DEAP_SEX_AGE_RT", "ILOSTAT_LFS", "Unemployment rate 15+, % (national LFS)", **T15)
s("unemployment_lfs_male_pct", "ILO_UNE_DEAP_SEX_AGE_RT", "ILOSTAT_LFS", "Unemployment rate 15+, men, %", Gender_Code="M", Age_Group_Code="AGE_YTHADULT_YGE15")
s("unemployment_lfs_female_pct", "ILO_UNE_DEAP_SEX_AGE_RT", "ILOSTAT_LFS", "Unemployment rate 15+, women, %", Gender_Code="F", Age_Group_Code="AGE_YTHADULT_YGE15")
s("unemployment_youth_lfs_pct", "ILO_UNE_DEAP_SEX_AGE_RT", "ILOSTAT_LFS", "Unemployment rate 15-24, %", Gender_Code="T", Age_Group_Code="AGE_YTHADULT_Y15-24")
s("unemployment_urban_pct", "ILO_UNE_DEAP_SEX_GEO_RT", "ILOSTAT_LFS", "Unemployment rate, urban areas, %", Gender_Code="T", Urban_Rural_Code="U")
s("unemployment_rural_pct", "ILO_UNE_DEAP_SEX_GEO_RT", "ILOSTAT_LFS", "Unemployment rate, rural areas, %", Gender_Code="T", Urban_Rural_Code="R")
for e, nm in [("LTB", "less_than_basic"), ("BAS", "basic"), ("INT", "intermediate"), ("ADV", "advanced")]:
    s(f"unemployment_edu_{nm}_pct", "ILO_UNE_DEAP_SEX_EDU_RT", "ILOSTAT_LFS", f"Unemployment rate, {nm.replace('_', ' ')} education, %",
      Gender_Code="T", Education_Code=f"EDU_AGGREGATE_{e}")
s("labour_force_lfs_thousand", "ILO_EAP_TEAP_SEX_AGE_NB", "ILOSTAT_LFS", "Labour force 15+, thousands (LFS)", **T15)
s("employed_lfs_thousand", "ILO_EMP_TEMP_SEX_AGE_NB", "ILOSTAT_LFS", "Employed persons 15+, thousands (LFS)", **T15)
s("unemployed_lfs_thousand", "ILO_UNE_TUNE_SEX_AGE_NB", "ILOSTAT_LFS", "Unemployed persons 15+, thousands (LFS)", **T15)
s("lfpr_lfs_pct", "ILO_EAP_DWAP_SEX_AGE_RT", "ILOSTAT_LFS", "Labour force participation rate 15+, % (LFS)", **T15)
s("lfpr_female_lfs_pct", "ILO_EAP_DWAP_SEX_AGE_RT", "ILOSTAT_LFS", "Labour force participation rate 15+, women, %", Gender_Code="F", Age_Group_Code="AGE_YTHADULT_YGE15")
s("informal_employment_rate_pct", "ILO_EMP_NIFL_SEX_RT", "ILOSTAT_LFS", "Informal employment as % of total employment (LFS)", Gender_Code="T")
s("informal_employment_thousand", "ILO_EMP_NIFL_SEX_NB", "ILOSTAT_LFS", "Informal employment, thousands (LFS)", Gender_Code="T")
s("youth_neet_lfs_pct", "ILO_SDG_0861_SEX_RT", "ILOSTAT_LFS", "Youth 15-24 not in employment, education or training, % (LFS)", Gender_Code="T")
s("lu2_unemp_underemp_pct", "ILO_LUU_XLU2_SEX_RT", "ILOSTAT_LFS", "LU2: time-related underemployment + unemployment, % of extended labour force", Gender_Code="T")
s("employment_public_thousand", "ILO_EMP_TEMP_SEX_INS_NB", "ILOSTAT_LFS", "Employment in the public sector, thousands", Gender_Code="T", Sector_Code="INS_SECTOR_PUB")
s("employment_private_thousand", "ILO_EMP_TEMP_SEX_INS_NB", "ILOSTAT_LFS", "Employment in the private sector, thousands", Gender_Code="T", Sector_Code="INS_SECTOR_PRI")
# ---- Pillar 3: migration / remittances (BOP) + poverty
s("remittances_workers_usd_bop", "IMF_BOP_D752W_S1W_CD_T", "IMF_BOP", "Workers' remittances received (credit), USD (IMF BOP, calendar year)")
s("personal_transfers_usd_bop", "IMF_BOP_D752_S1W_CD_T", "IMF_BOP", "Personal transfers received (credit), USD (IMF BOP, calendar year)")
s("poverty_national_line_pct", "WB_SI_POV_NAHC", "WB_WDI", "Poverty headcount at the national poverty line, % (CAPMAS HIECS via WDI; survey years only)")
s("poverty_3usd_pip_pct", "PIP_POVERTY_HEADCOUNT", "WB_PIP", "Poverty headcount at $3.00/day (2021 PPP), % (survey years)", Urban_Rural_Code="T", Category="$3.00/day (2021 PPP)")
s("poverty_4_20usd_pip_pct", "PIP_POVERTY_HEADCOUNT", "WB_PIP", "Poverty headcount at $4.20/day (2021 PPP), % (survey years)", Urban_Rural_Code="T", Category="$4.20/day (2021 PPP)")
s("poverty_8_30usd_pip_pct", "PIP_POVERTY_HEADCOUNT", "WB_PIP", "Poverty headcount at $8.30/day (2021 PPP), % (survey years)", Urban_Rural_Code="T", Category="$8.30/day (2021 PPP)")
s("gini_pip", "PIP_GINI", "WB_PIP", "Gini index of consumption, 0-1 scale (PIP, survey years)", Urban_Rural_Code="T")
s("mean_welfare_pip_usd_day", "PIP_MEAN_WELFARE", "WB_PIP", "Mean consumption per capita, 2021 PPP USD/day (PIP, survey years)", Urban_Rural_Code="T")


def G(col):
    """year-on-year % change, only between consecutive calendar years."""
    return (f"CASE WHEN LAG([Year]) OVER (ORDER BY [Year]) = [Year] - 1 AND LAG({col}) OVER (ORDER BY [Year]) <> 0 "
            f"THEN 100.0 * ({col} / LAG({col}) OVER (ORDER BY [Year]) - 1) END")


# derived: name -> (expression over the pivot #p (+ real wage cte), description). Evaluated in 2 stages.
DERIVED_1 = [
    ("real_wage_lfs_egp_2018", "wage_avg_monthly_lfs_egp / NULLIF(cpi_all_items_index_2018 / 100.0, 0)",
     "Average monthly LFS wage deflated by the CPI (2018 EGP) = wage / (CPI_2018=100 / 100)"),
    ("real_minimum_wage_egp_2018", "minimum_wage_monthly_egp / NULLIF(cpi_all_items_index_2018 / 100.0, 0)",
     "Minimum wage deflated by the CPI (2018 EGP)"),
    ("gender_wage_gap_pct", "100.0 * (1 - wage_avg_monthly_lfs_female_egp / NULLIF(wage_avg_monthly_lfs_male_egp, 0))",
     "Gender pay gap = 1 - female/male average monthly earnings, %"),
    ("urban_rural_unemployment_gap_pp", "unemployment_urban_pct - unemployment_rural_pct", "Urban minus rural unemployment rate, pp"),
    ("public_employment_share_pct", "100.0 * employment_public_thousand / NULLIF(employment_public_thousand + employment_private_thousand, 0)",
     "Public-sector share of employment (public / (public + private)), %"),
    ("min_wage_to_avg_wage_ratio", "minimum_wage_monthly_egp / NULLIF(wage_avg_monthly_lfs_egp, 0)", "Minimum wage / average LFS wage"),
    ("wage_series_flag", "CASE WHEN [Year] IN (2008, 2009) THEN 'LFS earnings 2008-2009 implausibly low vs 2010 (series start / break) - excluded from growth' "
                         "WHEN [Year] IN (2024) THEN 'ILO: break in series (methodology revised) - growth across 2023/2024 not comparable' END",
     "Quality flag for the LFS wage series (text)"),
]
DERIVED_2 = [
    ("inflation_cpi_imf_pct", G("cpi_all_items_index_2018"), "CPI inflation, annual average, % (from IMF annual index)"),
    ("inflation_food_pct", G("cpi_food_index_2018"), "Food & non-alcoholic beverages inflation, % (annual average index)"),
    ("inflation_housing_pct", G("cpi_housing_index_2018"), "Housing, water, electricity, gas inflation, %"),
    ("inflation_transport_pct", G("cpi_transport_index_2018"), "Transport inflation, %"),
    ("inflation_health_pct", G("cpi_health_index_2018"), "Health inflation, %"),
    ("inflation_education_pct", G("cpi_education_index_2018"), "Education inflation, %"),
    ("inflation_clothing_pct", G("cpi_clothing_index_2018"), "Clothing & footwear inflation, %"),
    ("wage_nominal_growth_pct", f"CASE WHEN [Year] >= 2011 THEN {G('wage_avg_monthly_lfs_egp')} END",
     "Nominal growth of average LFS wage, % (from 2011; 2008-2010 excluded, see wage_series_flag)"),
    ("real_wage_growth_pct", f"CASE WHEN [Year] >= 2011 THEN {G('real_wage_lfs_egp_2018')} END",
     "Real (CPI-deflated) growth of the average LFS wage, %"),
    ("real_minimum_wage_growth_pct", G("real_minimum_wage_egp_2018"), "Real growth of the minimum wage, %"),
    ("egp_depreciation_vs_usd_pct", G("usd_egp_avg_imf"), "Change in EGP per USD (annual average), % (positive = EGP weaker)"),
    ("remittances_workers_growth_pct", G("remittances_workers_usd_bop"), "Growth of workers' remittances (USD), %"),
]
DERIVED_3 = [
    ("wage_growth_minus_inflation_pp", "wage_nominal_growth_pct - inflation_cpi_imf_pct", "Nominal wage growth minus CPI inflation, pp (>0 = purchasing power gain)"),
    ("food_minus_headline_inflation_pp", "inflation_food_pct - inflation_cpi_imf_pct", "Food inflation minus headline inflation, pp"),
    ("real_deposit_rate_pp", "deposit_rate_pct - inflation_cpi_imf_pct", "Deposit rate minus CPI inflation (ex-post, simple difference), pp"),
    ("real_policy_rate_pp", "policy_rate_pct - inflation_cpi_imf_pct", "Policy-related rate minus CPI inflation (ex-post), pp"),
]


def _cond(flt: dict) -> str:
    return " AND ".join(f"o.{k} = N'{v}'" for k, v in flt.items())


def gen_mart_sql() -> str:
    names = [x[0] for x in S]
    rows = ",\n        ".join(
        f"(N'{n}', N'{ind}', N'{src}', N'{'; '.join(f'{k}={v}' for k, v in flt.items())}', N'{d.replace(chr(39), chr(39) * 2)}')" for n, ind, src, flt, d in S)
    der_rows = ",\n        ".join(f"(N'{n}', N'DERIVED', NULL, N'{e.replace(chr(39), chr(39) * 2)[:3900]}', N'{d.replace(chr(39), chr(39) * 2)}')"
                                   for n, e, d in DERIVED_1 + DERIVED_2 + DERIVED_3)
    union = "\nUNION ALL\n".join(
        f"SELECT o.[Year], N'{n}' AS Series_Name, o.Value, o.Obs_Status FROM analytics.vw_Observations o "
        f"WHERE o.Frequency_Code = 'A' AND o.Indicator_Code = '{ind}' AND o.Source_Code = '{src}'" + (f" AND {_cond(flt)}" if flt else "")
        for n, ind, src, flt, _d in S)
    piv = ",\n           ".join(f"MAX(CASE WHEN k.Series_Name = N'{n}' THEN k.Value END) AS {n}" for n in names)
    d1 = ",\n               ".join(f"{e} AS {n}" for n, e, _ in DERIVED_1)
    d2 = ",\n               ".join(f"{e} AS {n}" for n, e, _ in DERIVED_2)
    d3 = ",\n               ".join(f"{e} AS {n}" for n, e, _ in DERIVED_3)
    new_cols = names + [n for n, *_ in DERIVED_1 + DERIVED_2 + DERIVED_3]
    return f"""/* ------------------------------------------------------------------ mart_annual_panel integration
   * analytics.mart_annual_panel_v0_backup = verbatim copy of the original 27 x 73 table (created by the loader, never modified)
   * analytics.Mart_Series_Map             = definition of every NEW column (selection filters or formula)
   * analytics.vw_Annual_Key_Series        = the selected annual observations in long form (one row per Year x Series)
   * analytics.usp_Build_Mart_Annual_Panel = rebuilds analytics.mart_annual_panel = v0 columns (unchanged) + {len(new_cols)} new columns
*/
IF OBJECT_ID(N'analytics.Mart_Series_Map', N'U') IS NOT NULL DROP TABLE analytics.Mart_Series_Map;
CREATE TABLE analytics.Mart_Series_Map (
    Series_Name    NVARCHAR(80)  NOT NULL CONSTRAINT PK_Mart_Series_Map PRIMARY KEY,
    Indicator_Code NVARCHAR(80)  NOT NULL,      -- 'DERIVED' for computed columns
    Source_Code    NVARCHAR(40)  NULL,
    Selection_Or_Formula NVARCHAR(4000) NULL,
    Description    NVARCHAR(400) NOT NULL
);
INSERT analytics.Mart_Series_Map VALUES
        {rows},
        {der_rows};
GO
CREATE OR ALTER VIEW analytics.vw_Annual_Key_Series AS
{union};
GO
CREATE OR ALTER PROCEDURE analytics.usp_Build_Mart_Annual_Panel
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    IF OBJECT_ID(N'analytics.mart_annual_panel_v0_backup', N'U') IS NULL
        THROW 50001, 'analytics.mart_annual_panel_v0_backup missing - run the Python loader first (it backs up the original panel).', 1;
    -- guard: every selected series must give at most ONE value per year
    IF EXISTS (SELECT 1 FROM analytics.vw_Annual_Key_Series GROUP BY [Year], Series_Name HAVING COUNT(*) > 1)
        THROW 50002, 'ambiguous mart series (more than one value per year) - check analytics.vw_Annual_Key_Series', 1;

    SELECT k.[Year],
           {piv}
    INTO #p
    FROM analytics.vw_Annual_Key_Series k
    GROUP BY k.[Year];

    BEGIN TRANSACTION;
        IF OBJECT_ID(N'analytics.mart_annual_panel', N'U') IS NOT NULL DROP TABLE analytics.mart_annual_panel;
        ;WITH a AS (SELECT p.*, {d1} FROM #p p),
              b AS (SELECT a.*, {d2} FROM a),
              c AS (SELECT b.*, {d3} FROM b)
        SELECT v.*,                                   -- the 73 original columns, unchanged
               c.{", c.".join(new_cols)},
               CAST(SYSUTCDATETIME() AS DATETIME2(0)) AS mart_built_at_utc,
               CAST(CASE WHEN v.[year] BETWEEN 2010 AND 2026 THEN 1 ELSE 0 END AS BIT) AS in_target_window_2010_2026
        INTO analytics.mart_annual_panel
        FROM analytics.mart_annual_panel_v0_backup v
        LEFT JOIN c ON c.[Year] = v.[year];
        ALTER TABLE analytics.mart_annual_panel ALTER COLUMN [year] BIGINT NOT NULL;
        ALTER TABLE analytics.mart_annual_panel ADD CONSTRAINT PK_mart_annual_panel PRIMARY KEY ([year]);
    COMMIT TRANSACTION;
    SELECT COUNT(*) AS mart_rows, (SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID(N'analytics.mart_annual_panel')) AS mart_columns
    FROM analytics.mart_annual_panel;
END
GO
"""


NEW_COLUMNS_DOC = lambda: [(n, d, f"{ind} | {src} | {flt}") for n, ind, src, flt, d in S] + \
    [(n, d, f"DERIVED: {e[:200]}") for n, e, d in DERIVED_1 + DERIVED_2 + DERIVED_3]
