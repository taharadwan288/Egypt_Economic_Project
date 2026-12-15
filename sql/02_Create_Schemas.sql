/* =====================================================================================
   02_Create_Schemas.sql
     staging   : landing tables (raw-but-typed rows from Python) + copies of the legacy SQLite tables
     dbo       : conformed dimensions and fact tables (star schema)
     analytics : integrated marts (mart_annual_panel) and analytical views for SQL / Power BI
     audit     : ETL runs, data-quality results, source registry, import history, missing data
   ===================================================================================== */
USE Egypt_Economic_DB;
GO
IF SCHEMA_ID(N'staging')   IS NULL EXEC (N'CREATE SCHEMA staging AUTHORIZATION dbo');
IF SCHEMA_ID(N'analytics') IS NULL EXEC (N'CREATE SCHEMA analytics AUTHORIZATION dbo');
IF SCHEMA_ID(N'audit')     IS NULL EXEC (N'CREATE SCHEMA audit AUTHORIZATION dbo');
GO
SELECT name AS schema_name FROM sys.schemas WHERE name IN (N'staging', N'dbo', N'analytics', N'audit') ORDER BY name;
GO
