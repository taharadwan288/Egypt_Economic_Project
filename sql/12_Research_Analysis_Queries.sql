/* 12_Research_Analysis_Queries.sql - research questions of the project (prices & wages, labour market, migration) */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
-- 1-3. Wage growth vs inflation, real wage growth, purchasing power
SELECT [Year], wage_avg_monthly_lfs_egp, wage_nominal_growth_pct, inflation_cpi_imf_pct, real_wage_growth_pct,
       wage_growth_minus_inflation_pp, real_wage_lfs_egp_2018, wage_series_flag
FROM analytics.vw_Real_Wage_Growth WHERE [Year] BETWEEN 2010 AND 2026 ORDER BY [Year];
SELECT [Year], Commodity_Name_EN, Avg_Price_EGP_per_Unit, Units_Per_Avg_Monthly_Wage, Units_Per_Minimum_Wage
FROM analytics.vw_Purchasing_Power ORDER BY Commodity_Name_EN, [Year];
-- 4. Unemployment by gender
SELECT [year], unemployment_lfs_male_pct, unemployment_lfs_female_pct,
       unemployment_lfs_female_pct - unemployment_lfs_male_pct AS gender_gap_pp
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 5. Unemployment by governorate: not available in the downloaded sources (national value shown; see audit.Missing_Data_Log)
SELECT o.[Year], o.Governorate_Code, o.Value AS unemployment_pct FROM analytics.vw_Observations o
WHERE o.Indicator_Code = 'ILO_UNE_DEAP_SEX_AGE_RT' AND o.Frequency_Code = 'A' AND o.Gender_Code = 'T'
  AND o.Age_Group_Code = 'AGE_YTHADULT_YGE15' ORDER BY o.[Year];
-- 6. Urban vs rural unemployment
SELECT [year], unemployment_urban_pct, unemployment_rural_pct, urban_rural_unemployment_gap_pp
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 7. Unemployment by education
SELECT [Year], Education_Name_EN, Value AS unemployment_pct FROM analytics.vw_Labor_Force_Annual
WHERE Indicator_Code = 'ILO_UNE_DEAP_SEX_EDU_RT' AND Gender_Code = 'T' AND Education_Code LIKE 'EDU_AGGREGATE[_]%'
ORDER BY Education_Name_EN, [Year];
-- 8. Food inflation trends
SELECT [year], inflation_cpi_imf_pct, inflation_food_pct, food_minus_headline_inflation_pp
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 9. Interest rates vs inflation
SELECT [year], policy_rate_pct, deposit_rate_pct, lending_rate_pct, inflation_cpi_imf_pct, real_deposit_rate_pp, real_policy_rate_pp
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 10. Exchange-rate depreciation
SELECT [year], usd_egp_avg_imf, usd_egp_eop_imf, egp_depreciation_vs_usd_pct
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 11. Remittance trends
SELECT [year], remittances_workers_usd_bop / 1e9 AS workers_remittances_usd_bn, remittances_workers_growth_pct,
       remittances_received_usd / 1e9 AS wb_remittances_usd_bn
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 12. Poverty trends
SELECT [Year], Indicator_Code, Category, Value, Period_Label FROM analytics.vw_Poverty_By_Governorate
WHERE Indicator_Code IN ('PIP_POVERTY_HEADCOUNT', 'WB_SI_POV_NAHC', 'PIP_GINI') ORDER BY Indicator_Code, Category, [Year];
-- 13. Population-adjusted indicators
SELECT [year], population_total, remittances_per_capita_usd, emigration_per_100k_population,
       unemployed_lfs_thousand * 1000.0 / NULLIF(population_total, 0) * 1000 AS unemployed_per_1000_people
FROM analytics.mart_annual_panel WHERE [year] BETWEEN 2010 AND 2026 ORDER BY [year];
-- 14. Migration trends vs economic pressure
SELECT * FROM analytics.vw_Migration_Trends WHERE [Year] BETWEEN 2010 AND 2026 ORDER BY [Year];
-- 15. Missing data coverage
SELECT * FROM audit.Missing_Data_Log ORDER BY Target_Fact, Requirement;
GO
