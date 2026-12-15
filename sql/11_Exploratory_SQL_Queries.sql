/* 11_Exploratory_SQL_Queries.sql - quick tour of the database */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
SELECT Pillar, Fact_Table, COUNT(DISTINCT Indicator_Code) AS indicators, COUNT(*) AS observations
FROM analytics.vw_Observations GROUP BY Pillar, Fact_Table ORDER BY Pillar, Fact_Table;
SELECT Source_Code, COUNT(*) AS observations, MIN(Period_Start) AS first_period, MAX(Period_Start) AS last_period
FROM analytics.vw_Observations GROUP BY Source_Code ORDER BY observations DESC;
SELECT TOP 20 Indicator_Code, Indicator_Name, Target_Fact, Unit FROM dbo.Dim_Indicator ORDER BY Target_Fact, Indicator_Code;
-- latest monthly CPI and USD rate
SELECT TOP 6 Month_Start, Expenditure_Code, CPI_Index_2018, MoM_Pct FROM analytics.vw_Inflation_Monthly
WHERE Expenditure_Code IN ('CP00', 'CP01') ORDER BY Month_Start DESC;
SELECT TOP 6 Month_Start, Currency_Code, IMF_Avg_EGP, CBE_Avg_EGP, YoY_Change_Pct FROM analytics.vw_Exchange_Rate_Trends
WHERE Currency_Code = 'USD' ORDER BY Month_Start DESC;
-- governorates and top emigration destinations
SELECT Governorate_Code, Governorate_Name_EN, Governorate_Name_AR, Region_EN FROM dbo.Dim_Governorate ORDER BY Governorate_Code;
SELECT TOP 10 c.Country_Name_EN, SUM(f.Value) AS emigrants_2010_2023
FROM dbo.Fact_Migration f
JOIN dbo.Dim_Destination_Country c ON c.Country_Key = f.Country_Key
JOIN dbo.Dim_Indicator i ON i.Indicator_Key = f.Indicator_Key
WHERE i.Indicator_Code = 'CAPMAS_MIG_7652' AND c.ISO3 NOT IN ('NA', 'WLD') AND f.Notes LIKE 'additive_component=1%'
GROUP BY c.Country_Name_EN ORDER BY emigrants_2010_2023 DESC;
GO
