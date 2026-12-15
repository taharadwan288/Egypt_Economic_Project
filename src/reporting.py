"""Reports exported from the loaded database (data/reports) + audit.Missing_Data_Log."""
from __future__ import annotations

import pandas as pd

from src.config import REPORTS
from src.load_sqlserver import connect, query

# requirement -> (fact, scope, status, reason, suggested source)
MISSING = [
    ("Fact_Wages", "Wages by governorate", "Governorate", "UNAVAILABLE", "Not published by ILOSTAT/IMF/WB; CAPMAS portal not machine-readable", "CAPMAS Annual Bulletin of Employment, Wages & Hours of Work"),
    ("Fact_Wages", "Minimum wage 2014-2021 and effective dates of decrees", "Year", "UNAVAILABLE", "ILOSTAT EAR_INEE has no values 2014-2021", "Official Gazette / National Council for Wages decrees"),
    ("Fact_Wages", "Monthly wages", "Month", "UNAVAILABLE", "Earnings are published annually / quarterly only", "CAPMAS quarterly bulletins"),
    ("Fact_Wages", "Private-sector average wage (separate series)", "Sector", "PARTIALLY_VERIFIED", "Public-sector wage available (EAR_PMTA); private only via sector breakdowns", "CAPMAS EWH bulletin"),
    ("Fact_Labor_Force", "Unemployment by governorate", "Governorate", "UNAVAILABLE", "ILOSTAT has national and urban/rural only", "CAPMAS LFS annual bulletin (governorate tables)"),
    ("Fact_Labor_Force", "Quarterly LFS for 2025-2026", "Quarter", "UNAVAILABLE", "ILOSTAT quarterly series end 2024Q4", "CAPMAS quarterly LFS press releases"),
    ("Fact_Inflation", "Urban vs rural CPI, CPI by governorate", "Urban_Rural / Governorate", "UNAVAILABLE", "IMF CPI is one national series", "CAPMAS monthly CPI bulletin"),
    ("Fact_Inflation", "Core inflation monthly history", "Month", "PARTIALLY_VERIFIED", "Only the Sep-2026 CBE snapshot is loaded", "CBE inflation page (manual download)"),
    ("Fact_Poverty", "Poverty by governorate, urban/rural poverty, household income/expenditure", "Governorate / Urban_Rural", "UNAVAILABLE", "PIP/WDI provide national survey-year figures only", "CAPMAS HIECS reports"),
    ("Fact_Migration", "Migration 2024-2026; Egyptians abroad by destination (stock)", "Year / Country", "UNAVAILABLE", "Legacy CAPMAS data ends 2023; UN DESA blocked automated download (HTTP 403)", "UN DESA International Migrant Stock 2024 (manual)"),
    ("Fact_Remittances", "Monthly remittances", "Month", "UNAVAILABLE", "IMF BOP is quarterly/annual", "CBE monthly statistical bulletin (manual)"),
    ("Fact_Interest_Rates", "MPC decision-level policy corridor history 2010-2026", "Day", "PARTIALLY_VERIFIED", "IMF monthly rates to 2025-08 + Oct-2026 snapshot", "CBE MPC press releases (manual)"),
    ("Fact_Exchange_Rates", "Daily rates 2010-2023, buy/sell before 2024", "Day", "PARTIALLY_VERIFIED", "Daily CBE data only from 2024-01; IMF monthly from 2010", "CBE historical exchange rates (manual)"),
    ("Fact_Commodity_Prices", "Prices by governorate / market, bread prices", "Governorate / Market", "UNAVAILABLE", "WFP file has a national series and Cairo only", "CAPMAS average retail prices bulletin"),
    ("Fact_Informal_Sector", "Informal employment by governorate; ELMPS detail", "Governorate", "UNAVAILABLE", "ILOSTAT national/urban/rural only; ELMPS needs licence", "ERF ELMPS microdata (registration)"),
    ("Fact_Population", "Population by governorate after 2012, by age group per governorate", "Governorate / Year", "UNAVAILABLE", "Only the CAPMAS 2012 estimate is downloadable (HDX)", "CAPMAS annual population estimates / 2017 census"),
]


def build_all():
    REPORTS.mkdir(parents=True, exist_ok=True)
    cn = connect(); cur = cn.cursor()
    cur.execute("DELETE FROM audit.Missing_Data_Log")
    cur.executemany("INSERT audit.Missing_Data_Log (Target_Fact, Requirement, Dimension_Scope, Status, Reason, Suggested_Source) VALUES (?,?,?,?,?,?)",
                    [(f, r, sc, st, why, sug) for f, r, sc, st, why, sug in MISSING])
    cn.commit(); cn.close()
    query("""SELECT Fact_Table, Indicator_Code, MAX(Indicator_Name) Indicator_Name, Source_Code, Frequency_Code, COUNT(*) observations,
                    MIN(Period_Start) first_period, MAX(Period_Start) last_period,
                    COUNT(DISTINCT CASE WHEN [Year] BETWEEN 2010 AND 2026 THEN [Year] END) years_2010_2026
             FROM analytics.vw_Observations GROUP BY Fact_Table, Indicator_Code, Source_Code, Frequency_Code
             ORDER BY Fact_Table, Indicator_Code""").to_csv(REPORTS / "historical_coverage_report.csv", index=False, encoding="utf-8-sig")
    query("SELECT * FROM audit.Missing_Data_Log").to_csv(REPORTS / "missing_data_report.csv", index=False, encoding="utf-8-sig")
    query("SELECT * FROM audit.Source_Registry").to_csv(REPORTS / "source_registry.csv", index=False, encoding="utf-8-sig")
    query("SELECT * FROM audit.Data_Quality_Log WHERE Run_ID = (SELECT MAX(Run_ID) FROM audit.Data_Quality_Log)").to_csv(
        REPORTS / "data_quality_report.csv", index=False, encoding="utf-8-sig")
    dd = query("""SELECT c.TABLE_SCHEMA, c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.IS_NULLABLE,
                         m.Description, m.Selection_Or_Formula
                  FROM INFORMATION_SCHEMA.COLUMNS c
                  LEFT JOIN analytics.Mart_Series_Map m ON c.TABLE_NAME = 'mart_annual_panel' AND m.Series_Name = c.COLUMN_NAME
                  WHERE c.TABLE_SCHEMA IN ('dbo','analytics','audit') ORDER BY c.TABLE_SCHEMA, c.TABLE_NAME, c.ORDINAL_POSITION""")
    leg = query("SELECT [table], [column], description FROM staging.legacy_data_dictionary WHERE [table] = 'mart_annual_panel'")
    dd = dd.merge(leg.rename(columns={"column": "COLUMN_NAME", "description": "legacy_description"})[["COLUMN_NAME", "legacy_description"]],
                  how="left", on="COLUMN_NAME")
    dd.loc[dd.TABLE_NAME != "mart_annual_panel", "legacy_description"] = None
    dd["Description"] = dd.Description.fillna(dd.legacy_description)
    dd.drop(columns="legacy_description").to_csv(REPORTS / "data_dictionary.csv", index=False, encoding="utf-8-sig")
    query("SELECT * FROM dbo.Dim_Indicator ORDER BY Target_Fact, Indicator_Code").to_csv(REPORTS / "indicator_catalogue.csv", index=False, encoding="utf-8-sig")
    query("SELECT * FROM analytics.mart_annual_panel ORDER BY [year]").to_csv(REPORTS / "mart_annual_panel.csv", index=False, encoding="utf-8-sig")
