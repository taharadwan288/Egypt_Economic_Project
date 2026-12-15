/* 10_Data_Quality_Queries.sql - row counts, duplicates, status flags, coverage, load history */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
-- rows per fact table
SELECT Fact_Table, COUNT(*) AS rows_, COUNT(DISTINCT Indicator_Code) AS indicators, MIN([Year]) AS first_year, MAX([Year]) AS last_year
FROM analytics.vw_Observations GROUP BY Fact_Table ORDER BY Fact_Table;
-- duplicates on the natural key (must be 0 - also enforced by the unique indexes)
SELECT 'duplicate natural keys' AS check_name, COUNT(*) AS n FROM (
  SELECT Fact_Table, Indicator_Code, Frequency_Code, Date_Key, Governorate_Code, Urban_Rural_Code, Gender_Code, Age_Group_Code,
         Education_Code, Sector_Code, Expenditure_Code, Currency_Code, Commodity_Code, Country_ISO3, Market_Name, Category, Rate_Type,
         CPI_Base_Year, Source_Code, Source_Series_Ref
  FROM analytics.vw_Observations
  GROUP BY Fact_Table, Indicator_Code, Frequency_Code, Date_Key, Governorate_Code, Urban_Rural_Code, Gender_Code, Age_Group_Code,
           Education_Code, Sector_Code, Expenditure_Code, Currency_Code, Commodity_Code, Country_ISO3, Market_Name, Category, Rate_Type,
           CPI_Base_Year, Source_Code, Source_Series_Ref HAVING COUNT(*) > 1) d;
-- source flags kept as published (break in series / unreliable / suspect)
SELECT Fact_Table, Obs_Status, COUNT(*) AS n FROM analytics.vw_Observations
WHERE Obs_Status IS NOT NULL GROUP BY Fact_Table, Obs_Status ORDER BY Fact_Table, n DESC;
-- coverage 2010-2026 per indicator
SELECT Fact_Table, Indicator_Code, Source_Code, COUNT(DISTINCT [Year]) AS years_with_data_2010_2026, MIN([Year]) AS y0, MAX([Year]) AS y1
FROM analytics.vw_Observations WHERE [Year] BETWEEN 2010 AND 2026
GROUP BY Fact_Table, Indicator_Code, Source_Code ORDER BY Fact_Table, Indicator_Code;
-- load history and pre-load checks
SELECT Target_Table, SUM(Rows_Staged) staged, SUM(Rows_Inserted) inserted, SUM(Rows_Updated) updated, SUM(Rows_Rejected) rejected
FROM audit.Import_History GROUP BY Target_Table ORDER BY Target_Table;
SELECT Check_Group, Check_Name, Result, Rows_Affected FROM audit.Data_Quality_Log
WHERE Run_ID = (SELECT MAX(Run_ID) FROM audit.Data_Quality_Log) ORDER BY DQ_ID;
GO
