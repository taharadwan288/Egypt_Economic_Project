/* 14_Database_Refresh.sql - refresh after Python staged new data (python main.py --download --process --load)
   MERGEs the latest staged run into every fact (idempotent), rebuilds mart_annual_panel, updates statistics. */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
DECLARE @run INT = (SELECT MAX(Run_ID) FROM staging.Observation_Stage);
IF @run IS NULL
    PRINT 'Nothing staged - run: python main.py --process --load';
ELSE
BEGIN
    EXEC dbo.usp_Load_Fact_Wages @run;           EXEC dbo.usp_Load_Fact_Labor_Force @run;    EXEC dbo.usp_Load_Fact_Inflation @run;
    EXEC dbo.usp_Load_Fact_Poverty @run;         EXEC dbo.usp_Load_Fact_Migration @run;      EXEC dbo.usp_Load_Fact_Remittances @run;
    EXEC dbo.usp_Load_Fact_Interest_Rates @run;  EXEC dbo.usp_Load_Fact_Exchange_Rates @run; EXEC dbo.usp_Load_Fact_Commodity_Prices @run;
    EXEC dbo.usp_Load_Fact_Informal_Sector @run; EXEC dbo.usp_Load_Fact_Population @run;
    EXEC analytics.usp_Build_Mart_Annual_Panel;
    EXEC sp_updatestats;
END
GO
