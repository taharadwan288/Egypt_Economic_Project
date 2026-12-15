"""Builds every dimension table as a DataFrame and renders sql/08_Load_Dimension_Data.sql.

Members come from the sources themselves (ILO labels, IMF codelists, OCHA governorates, the legacy
country / commodity catalogues) plus a small static set (NA / Total members, frequencies, COICOP).
The SQL uses MERGE on the business code, so it is idempotent and never changes existing keys.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from src.config import RAW, ROOT, SQL_DIR
from src.sources import hdx, imf
from src.sources.legacy import read as legacy_read, wfp_commodity_code

GCC = {"SAU", "ARE", "KWT", "QAT", "BHR", "OMN"}
COICOP = {"CP00": "All items", "CP01": "Food and non-alcoholic beverages", "CP02": "Alcoholic beverages, tobacco and narcotics",
          "CP03": "Clothing and footwear", "CP04": "Housing, water, electricity, gas and other fuels",
          "CP05": "Furnishings, household equipment and routine household maintenance", "CP06": "Health", "CP07": "Transport",
          "CP08": "Communication", "CP09": "Recreation and culture", "CP10": "Education", "CP11": "Restaurants and hotels",
          "CP12": "Miscellaneous goods and services"}


def ilo_labels() -> dict[str, str]:
    lab = {}
    for f in (RAW / "ilostat").glob("ilo_*_EGY.csv"):
        d = pd.read_csv(f, encoding="utf-8-sig", low_memory=False)
        for c in ("classif1", "classif2"):
            if c in d and f"{c}.label" in d:
                lab.update(dict(zip(d[c], d[f"{c}.label"])))
    return {k: v for k, v in lab.items() if isinstance(k, str)}


def _age_bounds(code: str):
    m = re.search(r"Y(\d+)-(\d+)$", code)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"YGE(\d+)$", code)
    return (int(m.group(1)), None) if m else (None, None)


def build(stage: pd.DataFrame, indicators: pd.DataFrame) -> dict[str, pd.DataFrame]:
    lab = ilo_labels()
    D = {}
    D["Dim_Frequency"] = pd.DataFrame([("D", "Daily", 365, "Business-day observations"), ("M", "Monthly", 12, None), ("Q", "Quarterly", 4, None),
                                       ("A", "Annual (calendar year)", 1, None), ("FY", "Fiscal year (1 July - 30 June)", 1, "Egyptian fiscal year")],
                                      columns=["Frequency_Code", "Frequency_Name", "Periods_Per_Year", "Description"])
    D["Dim_Gender"] = pd.DataFrame([(0, "NA", "Not applicable", "غير منطبق"), (1, "T", "Total", "الإجمالي"), (2, "M", "Male", "ذكور"),
                                    (3, "F", "Female", "إناث")], columns=["Gender_Key", "Gender_Code", "Gender_Name_EN", "Gender_Name_AR"])
    D["Dim_Urban_Rural"] = pd.DataFrame([(0, "NA", "Not applicable", "غير منطبق"), (1, "T", "Total", "الإجمالي"), (2, "U", "Urban", "حضر"),
                                         (3, "R", "Rural", "ريف")], columns=["Urban_Rural_Key", "Urban_Rural_Code", "Urban_Rural_Name_EN", "Urban_Rural_Name_AR"])
    # ---- age
    rows = [("NA", "Not applicable", "NA", None, None, 0, 0)]
    for c in sorted(set(stage.age_group_code) - {"NA"}):
        a, b = _age_bounds(c)
        cls = c.split("_")[1] if c.startswith("AGE_") else "WB"
        name = lab.get(c, "").split(": ")[-1] or (f"{a}-{b}" if b is not None else f"{a}+")
        rows.append((c, name, cls, a, b, int(b is not None and b <= 24 and (a or 0) >= 15), None))
    D["Dim_Age_Group"] = pd.DataFrame(rows, columns=["Age_Group_Code", "Age_Group_Name_EN", "Classification", "Age_From", "Age_To", "Is_Youth", "Sort_Order"])
    D["Dim_Age_Group"]["Sort_Order"] = range(len(rows))
    # ---- education
    rows = [("NA", "Not applicable", "NA")]
    for c in sorted(set(stage.education_code) - {"NA"}):
        rows.append((c, lab.get(c, c).split(": ")[-1], {"EDU_AGGREGATE": "ILO aggregate levels", "EDU_ISCED11": "ISCED 2011",
                                                       "EDU_ISCED97": "ISCED 1997"}.get("_".join(c.split("_")[:2]), "other")))
    D["Dim_Education"] = pd.DataFrame(rows, columns=["Education_Code", "Education_Name_EN", "Classification"])
    D["Dim_Education"]["Sort_Order"] = range(len(rows))
    # ---- sector
    cls_map = {"ECO_ISIC4": "ISIC Rev.4 section", "ECO_ISIC3": "ISIC Rev.3.1 section", "ECO_SECTOR": "Broad sector",
               "ECO_AGGREGATE": "Aggregate sector", "INS_SECTOR": "Institutional sector (public/private)", "IND_SECTOR": "ILO industry sector"}
    rows = [("NA", "Not applicable", "NA", None, None)]
    for c in sorted(set(stage.sector_code) - {"NA"}):
        pre = "_".join(c.split("_")[:2])
        sec = c.split("_")[-1]
        rows.append((c, lab.get(c, c).split(": ")[-1], cls_map.get(pre, "other"),
                     sec if pre == "ECO_ISIC4" and len(sec) == 1 else None, None if sec == "TOTAL" else f"{pre}_TOTAL"))
    D["Dim_Sector"] = pd.DataFrame(rows, columns=["Sector_Code", "Sector_Name_EN", "Classification", "ISIC4_Section", "Parent_Sector_Code"])
    D["Dim_Sector"]["Sort_Order"] = range(len(rows))
    # ---- expenditure (COICOP names from the IMF codelist where available)
    cl = imf.codelists("CPI")
    rows = [("NA", "Not applicable", "NA")] + [(k, cl.get(k, v) if k != "CP00" else v, "COICOP 1999 division") for k, v in COICOP.items()]
    rows.append(("CORE", "Core CPI (CBE definition: excludes fruit & vegetables and regulated items)", "CBE core measure"))
    D["Dim_Expenditure_Category"] = pd.DataFrame(rows, columns=["Expenditure_Code", "Expenditure_Name_EN", "Classification"])
    D["Dim_Expenditure_Category"]["Sort_Order"] = range(len(rows))
    # ---- currency
    cur = legacy_read("dim_currency")
    base = [("NA", "Not applicable", 1), ("EGP", "Egyptian Pound", 1), ("USD", "US Dollar", 1), ("EUR", "Euro", 1), ("XDR", "IMF Special Drawing Right", 1)]
    seen = {b[0] for b in base}
    rows = base + [(r.currency_code, r.currency_name, int(r.units_per_quote)) for r in cur.itertuples() if r.currency_code not in seen]
    D["Dim_Currency"] = pd.DataFrame(rows, columns=["Currency_Code", "Currency_Name_EN", "Units_Per_Quote"])
    # ---- commodity
    wc = legacy_read("dim_wfp_commodity")
    core = {"Rice", "Sugar", "Wheat flour", "Pasta", "Lentils", "Beans (fava, dry)", "Tomatoes", "Meat (chicken)"}
    w = wc.groupby("commodity_std").agg(category=("category", "first"), unit_std=("unit_std", "first")).reset_index()
    rows = [("NA", "Not applicable", None, None, 0)]
    rows += [(wfp_commodity_code(r.commodity_std), r.commodity_std, f"WFP: {r.category}", r.unit_std, int(r.commodity_std in core)) for r in w.itertuples()]
    fi = legacy_read("dim_fao_item")
    rows += [(f"FAO_{int(r.item_code)}", r.item_name, f"FAOSTAT: {r.item_group}" + (" (aggregate)" if r.is_aggregate == 1 else ""), "tonne", 0)
             for r in fi.itertuples()]
    known = {r[0] for r in rows}
    for c in sorted(set(stage.commodity_code) - known):   # new WFP commodities not in the legacy catalogue
        rows.append((c, c.replace("WFP_", "").replace("_", " ").title(), "WFP: new in latest download", None, 0))
    D["Dim_Commodity"] = pd.DataFrame(rows, columns=["Commodity_Code", "Commodity_Name_EN", "Category", "Standard_Unit", "Is_Core_Basket"])
    # ---- countries
    dc = legacy_read("dim_country")
    rows = [("NA", None, "Not applicable", "غير منطبق", None, 0, 0), ("WLD", None, "World (all countries)", "العالم", None, 0, 0)]
    rows += [(r.iso3, None, r.country_en, r.country_ar, r.region_en, int(r.iso3 in GCC), int(r.is_historic_code or 0)) for r in dc.itertuples()]
    D["Dim_Destination_Country"] = pd.DataFrame(rows, columns=["ISO3", "M49_Code", "Country_Name_EN", "Country_Name_AR", "Region_EN", "Is_GCC", "Is_Historic_Code"])
    # ---- governorates
    D["Dim_Governorate"] = hdx.governorates()
    # ---- sources
    cat = json.loads((ROOT / "config" / "source_catalog.json").read_text(encoding="utf-8"))
    rows = [(s["code"], s["organization"], s["dataset"], s.get("primary_producer"), s.get("url"), s.get("access"), s["status"], s.get("methodology"))
            for s in cat["sources"]]
    rows += [(s["code"], s["organization"], s["dataset"], None, s.get("url"), "Manual", s["status"], s.get("reason")) for s in cat["manual_sources"]]
    if "ILOSTAT_OTHER" in set(stage.source_code):
        rows.append(("ILOSTAT_OTHER", "International Labour Organization (ILOSTAT)", "ILOSTAT - other national source", None,
                     "https://ilostat.ilo.org/", "REST API (CSV)", "NEEDS_REVIEW", "Source label not recognised"))
    D["Dim_Source"] = pd.DataFrame(rows, columns=["Source_Code", "Organization", "Dataset_Name", "Primary_Producer", "Original_URL",
                                                  "Access_Method", "Verification_Status", "Notes"])
    # ---- indicators
    ind = indicators.drop_duplicates("indicator_code").copy()
    for c in ("is_derived", "derivation_method"):
        if c not in ind:
            ind[c] = None
    ind["is_derived"] = ind["is_derived"].fillna(0).astype(int)
    D["Dim_Indicator"] = ind.rename(columns={"indicator_code": "Indicator_Code", "indicator_name": "Indicator_Name", "target_fact": "Target_Fact",
                                             "pillar": "Pillar", "category": "Category", "unit": "Unit", "source_indicator_code": "Source_Indicator_Code",
                                             "definition": "Definition", "is_derived": "Is_Derived", "derivation_method": "Derivation_Method"})[
        ["Indicator_Code", "Indicator_Name", "Target_Fact", "Pillar", "Category", "Unit", "Source_Indicator_Code", "Definition", "Is_Derived", "Derivation_Method"]]
    return D


# ------------------------------------------------------------------------------------------- SQL rendering
BUSINESS_KEY = {"Dim_Frequency": "Frequency_Code", "Dim_Gender": "Gender_Code", "Dim_Urban_Rural": "Urban_Rural_Code",
                "Dim_Age_Group": "Age_Group_Code", "Dim_Education": "Education_Code", "Dim_Sector": "Sector_Code",
                "Dim_Expenditure_Category": "Expenditure_Code", "Dim_Currency": "Currency_Code", "Dim_Commodity": "Commodity_Code",
                "Dim_Destination_Country": "ISO3", "Dim_Governorate": "Governorate_Code", "Dim_Source": "Source_Code",
                "Dim_Indicator": "Indicator_Code"}
ORDER = list(BUSINESS_KEY)


def _lit(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
        return "NULL"
    if isinstance(v, (bool,)):
        return "1" if v else "0"
    if isinstance(v, (int,)) or (hasattr(v, "dtype") and str(getattr(v, "dtype", "")).startswith("int")):
        return str(int(v))
    if isinstance(v, float):
        return repr(v) if not float(v).is_integer() else str(int(v))
    return "N'" + str(v).replace("'", "''") + "'"


def render_sql(D: dict[str, pd.DataFrame]) -> str:
    out = ["""/* =====================================================================================
   08_Load_Dimension_Data.sql  -  GENERATED by src/dimensions.py (python main.py --process)
   * Dim_Date: generated for 1960-01-01 .. 2030-12-31 (calendar + Egyptian fiscal year attributes).
   * All other dimensions: MERGE on the business code -> idempotent, existing surrogate keys never change.
   Members come from the downloaded sources (ILO labels, IMF codelists, OCHA COD governorates) and the
   original project catalogues (countries, WFP / FAO commodities, CBE currencies).
   ===================================================================================== */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
GO
/* ------------------------------------------------------------------ Dim_Date */
IF NOT EXISTS (SELECT 1 FROM dbo.Dim_Date)
BEGIN
    SET DATEFIRST 7;
    ;WITH n AS (SELECT TOP (DATEDIFF(DAY, '1960-01-01', '2030-12-31') + 1)
                       ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) - 1 AS i
                FROM sys.all_objects a CROSS JOIN sys.all_objects b),
          d AS (SELECT DATEADD(DAY, i, CAST('1960-01-01' AS date)) AS dt FROM n)
    INSERT dbo.Dim_Date (Date_Key, Full_Date, [Year], [Quarter], [Month], Month_Name, Month_Short, Day_Of_Month, Day_Of_Week_ISO,
                         Day_Name, Year_Month, Year_Quarter, Is_Month_Start, Is_Quarter_Start, Is_Year_Start, Is_Egypt_Weekend,
                         Fiscal_Year_Start, Fiscal_Year_Label, Fiscal_Quarter)
    SELECT CONVERT(int, CONVERT(char(8), dt, 112)), dt, YEAR(dt), DATEPART(QUARTER, dt), MONTH(dt),
           DATENAME(MONTH, dt), LEFT(DATENAME(MONTH, dt), 3), DAY(dt),
           ((DATEPART(WEEKDAY, dt) + 5) % 7) + 1, DATENAME(WEEKDAY, dt),
           CONVERT(char(7), dt, 126), CONCAT(YEAR(dt), '-Q', DATEPART(QUARTER, dt)),
           CASE WHEN DAY(dt) = 1 THEN 1 ELSE 0 END,
           CASE WHEN DAY(dt) = 1 AND MONTH(dt) IN (1, 4, 7, 10) THEN 1 ELSE 0 END,
           CASE WHEN DAY(dt) = 1 AND MONTH(dt) = 1 THEN 1 ELSE 0 END,
           CASE WHEN DATENAME(WEEKDAY, dt) IN ('Friday', 'Saturday') THEN 1 ELSE 0 END,
           CASE WHEN MONTH(dt) >= 7 THEN YEAR(dt) ELSE YEAR(dt) - 1 END,
           CONCAT('FY', CASE WHEN MONTH(dt) >= 7 THEN YEAR(dt) ELSE YEAR(dt) - 1 END, '/',
                  RIGHT(CONCAT('0', (CASE WHEN MONTH(dt) >= 7 THEN YEAR(dt) + 1 ELSE YEAR(dt) END) % 100), 2)),
           ((MONTH(dt) + 5) % 12) / 3 + 1
    FROM d;
END
GO
"""]
    for t in ORDER:
        df = D[t]
        cols = list(df.columns)
        bk = BUSINESS_KEY[t]
        explicit_key = t in ("Dim_Gender", "Dim_Urban_Rural")
        upd = [c for c in cols if c != bk and not c.endswith("_Key")]
        vals = ",\n        ".join("(" + ", ".join(_lit(v) for v in row) + ")" for row in df.itertuples(index=False))
        out.append(f"/* ------------------------------------------------------------------ {t} ({len(df)} members) */")
        out.append(f"""MERGE dbo.{t} AS t
USING (VALUES
        {vals}
      ) AS s ({", ".join(cols)})
   ON t.{bk} = s.{bk}
WHEN MATCHED THEN UPDATE SET {", ".join(f"t.{c} = s.{c}" for c in upd)}
WHEN NOT MATCHED BY TARGET THEN INSERT ({", ".join(cols)}) VALUES ({", ".join("s." + c for c in cols)});
GO""")
        if explicit_key:
            pass
    out.append("""-- summary
SELECT 'Dim_Date' AS dimension, COUNT(*) AS members FROM dbo.Dim_Date
""" + "\n".join(f"UNION ALL SELECT '{t}', COUNT(*) FROM dbo.{t}" for t in ORDER) + ";\nGO\n")
    return "\n".join(out)


def write_sql(D) -> str:
    p = SQL_DIR / "08_Load_Dimension_Data.sql"
    p.write_text(render_sql(D), encoding="utf-8")
    return str(p)
