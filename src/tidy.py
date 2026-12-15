"""Common long ("tidy") observation format used between extraction and loading.

Every source parser returns a DataFrame with exactly STAGE_COLUMNS. Dimension columns hold
*codes* that exist in the SQL Server dimension tables (see sql/08_Load_Dimension_Data.sql):
  gender_code      : NA | T | M | F
  urban_rural_code : NA | T | U | R
  age_group_code   : NA | TOTAL | Y15+ | Y15-24 | Y25+ | Y15-64 | ...   (dbo.Dim_Age_Group)
  education_code   : NA | TOTAL | LTB | BAS | INT | ADV | UNK            (dbo.Dim_Education)
  sector_code      : NA | TOTAL | ISIC4_A ... | INS_PUB | INS_PRV ...    (dbo.Dim_Sector)
  governorate_code : EG (national) | EG01.. (OCHA/CAPMAS P-codes)       (dbo.Dim_Governorate)
Missing observations are never rows: value is always a real published number.
"""
from __future__ import annotations

import calendar
from datetime import date

import pandas as pd

STAGE_COLUMNS = [
    "target_fact", "indicator_code", "frequency", "period_start", "period_end", "period_label",
    "governorate_code", "urban_rural_code", "gender_code", "age_group_code", "education_code",
    "sector_code", "expenditure_code", "cpi_base_year", "currency_code", "commodity_code",
    "country_iso3", "market_name", "category", "rate_type", "source_code", "value", "unit",
    "obs_status", "source_series_ref", "source_file", "notes",
]
DEFAULTS = {
    "governorate_code": "EG", "urban_rural_code": "NA", "gender_code": "NA", "age_group_code": "NA",
    "education_code": "NA", "sector_code": "NA", "expenditure_code": "NA", "cpi_base_year": "",
    "currency_code": "NA", "commodity_code": "NA", "country_iso3": "NA", "market_name": "", "category": "",
    "rate_type": "", "obs_status": "", "source_series_ref": "", "source_file": "", "notes": "",
    "period_label": "",
}


def month_end(y: int, m: int) -> date:
    return date(y, m, calendar.monthrange(y, m)[1])


def period_bounds(freq: str, label: str) -> tuple[date, date]:
    """Parse '2024', '2024-Q3', '2024Q3', '2024-M07', '2024-07', '2024M07', '2024-07-15' (daily)."""
    s = str(label).strip()
    if freq == "A":
        y = int(s[:4]); return date(y, 1, 1), date(y, 12, 31)
    if freq == "FY":  # Egyptian fiscal year July-June, label = starting year
        y = int(s[:4]); return date(y, 7, 1), date(y + 1, 6, 30)
    if freq == "Q":
        y = int(s[:4]); q = int(s[-1]); m0 = 3 * (q - 1) + 1
        return date(y, m0, 1), month_end(y, m0 + 2)
    if freq == "M":
        y = int(s[:4]); m = int(s.replace("M", "-").replace("--", "-").split("-")[-1])
        return date(y, m, 1), month_end(y, m)
    if freq == "D":
        d = pd.Timestamp(s).date(); return d, d
    raise ValueError(f"unknown frequency {freq}")


def finalize(df: pd.DataFrame) -> pd.DataFrame:
    """Fill defaults, enforce column order, drop non-numeric values (never zero-fill)."""
    df = df.copy()
    for c, v in DEFAULTS.items():
        if c not in df.columns:
            df[c] = v
        else:
            df[c] = df[c].fillna(v)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df[df["value"].notna()]
    for c in ("period_start", "period_end"):
        df[c] = pd.to_datetime(df[c]).dt.date
    missing = [c for c in STAGE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"stage frame missing columns {missing}")
    return df[STAGE_COLUMNS].reset_index(drop=True)
