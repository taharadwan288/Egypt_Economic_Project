/* 13_Database_Validation.sql - structural tests; every row should show PASS */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
DECLARE @t TABLE (test NVARCHAR(200), result VARCHAR(4), detail NVARCHAR(400));
INSERT @t SELECT 'all foreign keys trusted and enabled', CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' untrusted/disabled')
FROM sys.foreign_keys WHERE is_not_trusted = 1 OR is_disabled = 1;
INSERT @t SELECT 'foreign keys present', CASE WHEN COUNT(*) >= 100 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' FKs') FROM sys.foreign_keys;
INSERT @t SELECT '11 fact tables populated', CASE WHEN COUNT(*) = 11 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' non-empty')
FROM (SELECT DISTINCT Fact_Table FROM analytics.vw_Observations) x;
INSERT @t SELECT 'mart: original 27 rows preserved',
       CASE WHEN (SELECT COUNT(*) FROM analytics.mart_annual_panel) = (SELECT COUNT(*) FROM analytics.mart_annual_panel_v0_backup) THEN 'PASS' ELSE 'FAIL' END,
       CONCAT((SELECT COUNT(*) FROM analytics.mart_annual_panel), ' rows');
DECLARE @cols NVARCHAR(MAX) = (SELECT STRING_AGG(QUOTENAME(name), ',') FROM sys.columns WHERE object_id = OBJECT_ID('analytics.mart_annual_panel_v0_backup'));
DECLARE @n INT, @sql NVARCHAR(MAX) = N'SELECT @n = COUNT(*) FROM (SELECT ' + @cols + N' FROM analytics.mart_annual_panel_v0_backup EXCEPT SELECT ' + @cols + N' FROM analytics.mart_annual_panel) d';
EXEC sp_executesql @sql, N'@n INT OUTPUT', @n OUTPUT;
INSERT @t VALUES ('mart: original 73 columns identical to the original (EXCEPT)', CASE WHEN @n = 0 THEN 'PASS' ELSE 'FAIL' END, CONCAT(@n, ' differing rows'));
INSERT @t SELECT 'legacy tables copied', CASE WHEN COUNT(*) = 32 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' staging.legacy_* tables')
FROM sys.tables WHERE schema_id = SCHEMA_ID('staging') AND name LIKE 'legacy[_]%';
INSERT @t SELECT 'legacy fact_wb_observation rows', CASE WHEN COUNT(*) = 66189 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' rows') FROM staging.legacy_fact_wb_observation;
INSERT @t SELECT 'legacy fact_migration -> Fact_Migration', CASE WHEN COUNT(*) = 12405 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' rows')
FROM dbo.Fact_Migration f JOIN dbo.Dim_Source s ON s.Source_Key = f.Source_Key WHERE s.Source_Code = 'LEGACY_CAPMAS_MIGRATION';
INSERT @t SELECT 'no rejected staging rows', CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' rejects') FROM staging.Observation_Reject;
INSERT @t SELECT 'mart series unambiguous (1 value per year)', CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' ambiguous')
FROM (SELECT [Year], Series_Name FROM analytics.vw_Annual_Key_Series GROUP BY [Year], Series_Name HAVING COUNT(*) > 1) x;
INSERT @t SELECT 'analytical views present', CASE WHEN COUNT(*) >= 13 THEN 'PASS' ELSE 'FAIL' END, CONCAT(COUNT(*), ' views')
FROM sys.views WHERE schema_id = SCHEMA_ID('analytics');
SELECT * FROM @t;
GO
