/* =====================================================================================
   01_Create_Database.sql  -  Egypt Economic Database (Egypt_Economic_DB)
   Idempotent: safe to run repeatedly. Does NOT drop an existing database.
   Run in SSMS (or sqlcmd -S localhost -E -C -i 01_Create_Database.sql).
   ===================================================================================== */
SET NOCOUNT ON;
GO
IF DB_ID(N'Egypt_Economic_DB') IS NULL
BEGIN
    PRINT 'Creating database Egypt_Economic_DB ...';
    CREATE DATABASE Egypt_Economic_DB;
END
ELSE
    PRINT 'Database Egypt_Economic_DB already exists - left unchanged.';
GO
-- Analytical database: simple recovery keeps the log small; backups are taken explicitly.
ALTER DATABASE Egypt_Economic_DB SET RECOVERY SIMPLE;
GO
USE Egypt_Economic_DB;
GO
DECLARE @lvl INT = (SELECT compatibility_level FROM sys.databases WHERE name = DB_NAME());
PRINT 'Database ready: ' + DB_NAME() + ' (compatibility level ' + CAST(@lvl AS varchar(10)) + ')';
GO
