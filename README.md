# Egypt Economic Database (`Egypt_Economic_DB`)

قاعدة بيانات SQL Server واحدة تجمع كل بيانات مشروع **فجوة الرفاهية الاقتصادية في مصر** (الأسعار والأجور، سوق العمل، الهجرة):
البيانات الأصلية للمشروع + بيانات رسمية جديدة تم تنزيلها فعليًا (2026-11-29).

One SQL Server database that combines the original project data with newly downloaded official data
for the three research pillars (prices & wages, labour market, migration).

## What is inside (verified on SQL Server 2022, 2026-11-29)

| Item | Count |
|---|---|
| Fact tables (dbo.Fact_*) | 11 — 157,995 observations, 0 rejected, 0 duplicates |
| Dimension tables (dbo.Dim_*) | 14 (Date 1960–2030, Governorate 27 + national + 2 historic, Indicator 294, …) |
| Original project tables (staging.legacy_*) | 32 — copied unchanged from `egypt_economic_gap.db` |
| `analytics.mart_annual_panel` | 27 years (2000–2026) × 152 columns = original 73 columns (identical, tested) + 77 new |
| Analytical views (analytics.vw_*) | 13 |
| Foreign keys | 111, all trusted |
| Raw files downloaded | 117 files (ILOSTAT 51, World Bank 45, PIP 3, IMF 8, HDX 6 + catalogues) |

Rows per fact table: Labor_Force 53,458 · Exchange_Rates 39,225 · Commodity_Prices 21,597 · Inflation 16,278 ·
Migration 12,449 · Informal_Sector 6,365 · Wages 4,883 · Interest_Rates 2,057 · Remittances 660 · Population 512 · Poverty 511.

## Sources
| Source | What | Coverage |
|---|---|---|
| ILOSTAT (CAPMAS Labour Force Survey) | wages (avg/median, by sex, sector, urban/rural, education), minimum wage, labour force, unemployment by sex/age/education/urban-rural, informal employment | 2000–2025 annual, 2003–2024 quarterly |
| IMF SDMX (data from CAPMAS / CBE) | monthly CPI by COICOP group (food, housing, transport, health, education…), USD/EUR exchange rates, deposit/lending/policy/T-bill rates, remittances (BOP) | 2010–2026 monthly |
| World Bank WDI + PIP | population, poverty, Gini, remittances, rates (annual) | 1990–2025 |
| WFP via HDX | retail food prices (adds Sep-2026 + 42 rows to the original data) | 2010-08 – 2026-09 |
| OCHA HDX (CAPMAS) | governorate names (AR/EN) + 2012 population by governorate | 2012 |
| Original project (`egypt_economic_gap.db`) | CBE daily FX 2024–2026, WFP, FAOSTAT, CAPMAS migration 2010–2023, World Bank 3,602 indicators, CBE snapshot | as delivered |

Full list with URLs, SHA-256 and retrieval times: `audit.Source_Registry` / `data/reports/source_registry.csv`.
Cross-checks that passed: World Bank API = original WB data (1,396 values identical); CBE daily FX vs IMF monthly (mean gap 0.11%);
original WFP rows = today's WFP file (3,661 rows, 0 differences).

## Install on another PC (SSMS)
1. Restore the backup: SSMS → Databases → Restore Database → Device → `database/backups/Egypt_Economic_DB_20261129.bak`.
   **or** rebuild from scripts + Python (step 2).
2. Rebuild:
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python main.py --all
```
`--all` = download → process → deploy (sql/01–08) → load → analytics (09–13) → report → backup. Every step is rerunnable;
reloading the same data inserts 0 rows (tested).

## SQL scripts (`sql/`)
01 database · 02 schemas (staging, dbo, analytics, audit) · 03 dimensions · 04 facts · 05 staging + audit tables · 06 indexes/unique keys ·
07 foreign keys · 08 dimension data · 09 views + mart integration · 10 data-quality queries · 11 exploratory · 12 research questions ·
13 validation (all PASS) · 14 refresh. `sql/procs/usp_Load_Facts.sql` = MERGE procedures.

Start in SSMS with: `SELECT * FROM analytics.vw_Economic_Overview ORDER BY [Year];`
For Power BI: connect to `Egypt_Economic_DB` and use the `analytics.vw_*` views or the star schema (dbo).

## Data not available automatically (see `audit.Missing_Data_Log`)
* Governorate-level wages, unemployment, poverty, CPI → only in CAPMAS publications (website is a JavaScript app).
* CBE website (MPC decisions, daily FX before 2024, monthly remittances) refuses automated clients → IMF copies of CBE data used instead.
* UN DESA migrant stock 2024 → HTTP 403 for automated download; save the file manually in `data/raw/undesa/`.
* Minimum wage 2014–2021, migration after 2023, population by governorate after 2012.

Data were stored as published; source flags ("Break in series", "Unreliable", legacy "suspect") are kept in `Obs_Status`. Example:
LFS wages for 2008–2009 are implausibly low and are flagged in `mart_annual_panel.wage_series_flag`.
