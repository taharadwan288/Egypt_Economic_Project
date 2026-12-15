/* ------------------------------------------------------------------ analytical views (annual = published annual values;
   monthly series are aggregated only where stated, with the number of months shown) */
CREATE OR ALTER VIEW analytics.vw_Inflation_Annual AS
WITH ix AS (
    SELECT o.[Year], o.Expenditure_Code, e.Expenditure_Name_EN, o.Value AS CPI_Index_2018
    FROM analytics.vw_Observations o
    JOIN dbo.Dim_Expenditure_Category e ON e.Expenditure_Code = o.Expenditure_Code
    WHERE o.Indicator_Code = 'IMF_CPI_IX' AND o.Frequency_Code = 'A' AND o.Source_Code = 'IMF_CPI')
SELECT ix.[Year], ix.Expenditure_Code, ix.Expenditure_Name_EN, ix.CPI_Index_2018,
       CASE WHEN p.CPI_Index_2018 > 0 THEN 100.0 * (ix.CPI_Index_2018 / p.CPI_Index_2018 - 1) END AS Inflation_Annual_Avg_Pct,
       wb.Value AS WB_Inflation_Pct_CP00   -- World Bank FP.CPI.TOTL.ZG for cross-check (all items only)
FROM ix
LEFT JOIN ix p ON p.Expenditure_Code = ix.Expenditure_Code AND p.[Year] = ix.[Year] - 1
LEFT JOIN analytics.vw_Observations wb ON ix.Expenditure_Code = 'CP00' AND wb.Indicator_Code = 'WB_FP_CPI_TOTL_ZG' AND wb.[Year] = ix.[Year];
GO
CREATE OR ALTER VIEW analytics.vw_Inflation_Monthly AS
SELECT o.Period_Start AS Month_Start, o.[Year], o.[Month], o.Expenditure_Code, e.Expenditure_Name_EN,
       MAX(CASE WHEN o.Indicator_Code = 'IMF_CPI_IX' THEN o.Value END) AS CPI_Index_2018,
       MAX(CASE WHEN o.Indicator_Code = 'IMF_CPI_POP_PCH_PA_PT' THEN o.Value END) AS MoM_Pct,
       MAX(CASE WHEN o.Indicator_Code = 'IMF_CPI_YOY_PCH_PA_PT' THEN o.Value END) AS YoY_Pct_Published
FROM analytics.vw_Observations o
JOIN dbo.Dim_Expenditure_Category e ON e.Expenditure_Code = o.Expenditure_Code
WHERE o.Source_Code = 'IMF_CPI' AND o.Frequency_Code = 'M'
GROUP BY o.Period_Start, o.[Year], o.[Month], o.Expenditure_Code, e.Expenditure_Name_EN;
GO
CREATE OR ALTER VIEW analytics.vw_Wages_Annual AS
SELECT o.[Year], o.Indicator_Code, o.Indicator_Name, o.Source_Code, o.Gender_Code, o.Urban_Rural_Code, o.Age_Group_Code,
       o.Education_Code, o.Sector_Code, s.Sector_Name_EN, s.Classification AS Sector_Classification, o.Unit,
       o.Value AS Wage_EGP, cpi.Value AS CPI_Index_2018,
       CASE WHEN o.Unit LIKE 'EGP%' AND cpi.Value > 0 THEN o.Value / (cpi.Value / 100.0) END AS Real_Wage_EGP_2018,
       o.Obs_Status
FROM analytics.vw_Observations o
JOIN dbo.Dim_Sector s ON s.Sector_Code = o.Sector_Code
LEFT JOIN analytics.vw_Observations cpi ON cpi.Indicator_Code = 'IMF_CPI_IX' AND cpi.Frequency_Code = 'A'
      AND cpi.Expenditure_Code = 'CP00' AND cpi.[Year] = o.[Year]
WHERE o.Fact_Table = 'Fact_Wages' AND o.Frequency_Code = 'A';
GO
CREATE OR ALTER VIEW analytics.vw_Labor_Force_Annual AS
SELECT o.[Year], o.Indicator_Code, o.Indicator_Name, o.Source_Code, o.Gender_Code, g.Gender_Name_EN, o.Urban_Rural_Code,
       o.Age_Group_Code, a.Age_Group_Name_EN, o.Education_Code, ed.Education_Name_EN, o.Sector_Code, o.Category, o.Unit, o.Value, o.Obs_Status
FROM analytics.vw_Observations o
JOIN dbo.Dim_Gender g ON g.Gender_Code = o.Gender_Code
JOIN dbo.Dim_Age_Group a ON a.Age_Group_Code = o.Age_Group_Code
JOIN dbo.Dim_Education ed ON ed.Education_Code = o.Education_Code
WHERE o.Fact_Table IN ('Fact_Labor_Force', 'Fact_Informal_Sector') AND o.Frequency_Code = 'A';
GO
/* Purchasing power: how many kg of core staples one average monthly wage / minimum wage buys.
   Staple price = annual mean of monthly WFP retail prices (primary series, EGP per kg) - only years with >= 9 months. */
CREATE OR ALTER VIEW analytics.vw_Purchasing_Power AS
WITH price AS (
    SELECT o.[Year], o.Commodity_Code, c.Commodity_Name_EN, AVG(o.Value) AS Avg_Price_EGP_per_Unit,
           COUNT(DISTINCT o.[Month]) AS Months_With_Price, MAX(o.Unit) AS Unit
    FROM analytics.vw_Observations o
    JOIN dbo.Dim_Commodity c ON c.Commodity_Code = o.Commodity_Code
    WHERE o.Indicator_Code = 'WFP_RETAIL_PRICE_EGP_STD' AND o.Frequency_Code = 'M' AND c.Is_Core_Basket = 1
      AND (o.Obs_Status LIKE 'primary%' OR o.Obs_Status LIKE 'new_since_legacy%')
    GROUP BY o.[Year], o.Commodity_Code, c.Commodity_Name_EN)
SELECT p.[Year], p.Commodity_Code, p.Commodity_Name_EN, p.Unit, p.Months_With_Price, p.Avg_Price_EGP_per_Unit,
       m.wage_avg_monthly_lfs_egp, m.minimum_wage_monthly_egp,
       m.wage_avg_monthly_lfs_egp / NULLIF(p.Avg_Price_EGP_per_Unit, 0) AS Units_Per_Avg_Monthly_Wage,
       m.minimum_wage_monthly_egp / NULLIF(p.Avg_Price_EGP_per_Unit, 0) AS Units_Per_Minimum_Wage,
       m.wage_series_flag
FROM price p
LEFT JOIN analytics.mart_annual_panel m ON m.[year] = p.[Year]
WHERE p.Months_With_Price >= 9;
GO
CREATE OR ALTER VIEW analytics.vw_Real_Wage_Growth AS
SELECT [year] AS [Year], wage_avg_monthly_lfs_egp, cpi_all_items_index_2018, real_wage_lfs_egp_2018,
       wage_nominal_growth_pct, inflation_cpi_imf_pct, inflation_food_pct, real_wage_growth_pct, wage_growth_minus_inflation_pp,
       minimum_wage_monthly_egp, real_minimum_wage_egp_2018, real_minimum_wage_growth_pct, wage_series_flag
FROM analytics.mart_annual_panel
WHERE [year] >= 2000;
GO
/* Poverty by governorate: the downloadable official sources only give NATIONAL poverty (WDI / PIP survey years).
   The view therefore returns national rows plus governorate population; governorate poverty rates are documented
   as UNAVAILABLE in audit.Missing_Data_Log until CAPMAS HIECS governorate tables are added. */
CREATE OR ALTER VIEW analytics.vw_Poverty_By_Governorate AS
SELECT o.[Year], gv.Governorate_Code, gv.Governorate_Name_EN, gv.Governorate_Name_AR, gv.Region_EN,
       o.Urban_Rural_Code, o.Indicator_Code, o.Indicator_Name, o.Category, o.Unit, o.Value, o.Source_Code, o.Period_Label
FROM analytics.vw_Observations o
JOIN dbo.Dim_Governorate gv ON gv.Governorate_Code = o.Governorate_Code
WHERE o.Fact_Table = 'Fact_Poverty'
UNION ALL
SELECT o.[Year], gv.Governorate_Code, gv.Governorate_Name_EN, gv.Governorate_Name_AR, gv.Region_EN,
       o.Urban_Rural_Code, o.Indicator_Code, o.Indicator_Name, o.Gender_Code, o.Unit, o.Value, o.Source_Code, o.Period_Label
FROM analytics.vw_Observations o
JOIN dbo.Dim_Governorate gv ON gv.Governorate_Code = o.Governorate_Code
WHERE o.Indicator_Code = 'CAPMAS_POP_ESTIMATE_GOV';
GO
CREATE OR ALTER VIEW analytics.vw_Migration_Trends AS
SELECT [year] AS [Year], emigration_approved_plus_status, emigration_per_100k_population, egyptians_work_permits_abroad,
       work_permits_abroad_per_1000_labour_force, foreign_workers_private_sector, net_migration,
       remittances_received_usd, remittances_workers_usd_bop, personal_transfers_usd_bop, remittances_workers_growth_pct,
       remittances_per_capita_usd, inflation_cpi_imf_pct, egp_depreciation_vs_usd_pct, unemployment_lfs_pct,
       unemployment_youth_lfs_pct, real_wage_growth_pct, sparse_dataset_year_flags
FROM analytics.mart_annual_panel;
GO
CREATE OR ALTER VIEW analytics.vw_Exchange_Rate_Trends AS
WITH imf AS (
    SELECT o.Period_Start AS Month_Start, o.[Year], o.[Month], o.Currency_Code,
           MAX(CASE WHEN o.Rate_Type = 'PERIOD_AVG' THEN o.Value END) AS IMF_Avg_EGP,
           MAX(CASE WHEN o.Rate_Type = 'END_PERIOD' THEN o.Value END) AS IMF_EOP_EGP
    FROM analytics.vw_Observations o
    WHERE o.Source_Code = 'IMF_ER' AND o.Frequency_Code = 'M'
    GROUP BY o.Period_Start, o.[Year], o.[Month], o.Currency_Code),
cbe AS (   -- monthly mean of CBE daily average rates (per 1 unit; JPY quoted per 100)
    SELECT DATEFROMPARTS(o.[Year], o.[Month], 1) AS Month_Start, o.Currency_Code,
           AVG(o.Value / c.Units_Per_Quote) AS CBE_Avg_EGP, COUNT(*) AS CBE_Days
    FROM analytics.vw_Observations o
    JOIN dbo.Dim_Currency c ON c.Currency_Code = o.Currency_Code
    WHERE o.Indicator_Code = 'CBE_FX_OFFICIAL_RATE' AND o.Rate_Type = 'AVERAGE'
    GROUP BY DATEFROMPARTS(o.[Year], o.[Month], 1), o.Currency_Code),
m AS (
    SELECT COALESCE(i.Month_Start, b.Month_Start) AS Month_Start, COALESCE(i.Currency_Code, b.Currency_Code) AS Currency_Code,
           i.IMF_Avg_EGP, i.IMF_EOP_EGP, b.CBE_Avg_EGP, b.CBE_Days,
           COALESCE(i.IMF_Avg_EGP, b.CBE_Avg_EGP) AS Best_Avg_EGP
    FROM imf i FULL OUTER JOIN cbe b ON b.Month_Start = i.Month_Start AND b.Currency_Code = i.Currency_Code)
SELECT m.*, YEAR(m.Month_Start) AS [Year], MONTH(m.Month_Start) AS [Month],
       100.0 * (m.Best_Avg_EGP / NULLIF(LAG(m.Best_Avg_EGP) OVER (PARTITION BY m.Currency_Code ORDER BY m.Month_Start), 0) - 1) AS MoM_Change_Pct,
       100.0 * (m.Best_Avg_EGP / NULLIF(y.Best_Avg_EGP, 0) - 1) AS YoY_Change_Pct
FROM m
LEFT JOIN m y ON y.Currency_Code = m.Currency_Code AND y.Month_Start = DATEADD(YEAR, -1, m.Month_Start);
GO
CREATE OR ALTER VIEW analytics.vw_Economic_Overview AS
SELECT [year] AS [Year], in_target_window_2010_2026, gdp_growth_pct, gdp_per_capita_usd, population_total,
       inflation_cpi_imf_pct, inflation_food_pct, usd_egp_avg_imf, egp_depreciation_vs_usd_pct, policy_rate_pct, real_policy_rate_pp,
       wage_avg_monthly_lfs_egp, real_wage_growth_pct, wage_growth_minus_inflation_pp, minimum_wage_monthly_egp,
       unemployment_lfs_pct, unemployment_youth_lfs_pct, unemployment_lfs_female_pct, informal_employment_rate_pct,
       remittances_workers_usd_bop, emigration_approved_plus_status, poverty_national_line_pct, gini_pip
FROM analytics.mart_annual_panel;
GO
CREATE OR ALTER VIEW analytics.vw_mart_annual_panel AS
SELECT * FROM analytics.mart_annual_panel;
GO
