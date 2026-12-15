"""ILOSTAT -> Fact_Labor_Force / Fact_Wages / Fact_Informal_Sector.

ILOSTAT republishes Egypt's national statistics (CAPMAS Labour Force Survey 'BA:582',
CAPMAS 'Employment, Wages and Hours of Work' establishment bulletin, labour legislation for the
minimum wage). Classification codes are kept as published (e.g. AGE_YTHADULT_Y15-24,
ECO_ISIC4_C, EDU_AGGREGATE_ADV) so every row is traceable; Dim_* rows carry the labels.
Rule: a dimension the indicator is not broken down by is 'NA'; 'T' only when the source says Total.
"""
from __future__ import annotations

import pandas as pd

from src.config import RAW
from src.tidy import finalize, period_bounds

SKIP_PREFIX = ("CPI_",)  # ILO CPI = copy of IMF CPI (repository 'International Monetary Fund'); IMF used directly.
SOURCE_BY_LABEL = {"LFS": "ILOSTAT_LFS", "EC": "ILOSTAT_EWH", "ADM": "ILOSTAT_ADM", "CPS": "ILOSTAT_CPS"}


def target_fact(ind: str) -> str:
    if ind.startswith("EAR_"):
        return "Fact_Wages"
    if ind.startswith(("EMP_NIFL", "SDG_0831", "EMP_TEMP_SEX_IFL")):
        return "Fact_Informal_Sector"
    return "Fact_Labor_Force"


def unit_of(label: str, ind: str) -> str:
    l = label.lower()
    if ind.startswith("EAR_EHR"):
        return "EGP per hour"
    if ind.startswith(("EAR_EMT", "EAR_PMT", "EAR_INEE")):
        return "EGP per month"
    if "(%)" in l or ind.endswith("_RT"):
        return "percent"
    if "(thousands)" in l:
        return "thousand persons"
    if "gini" in l:
        return "index"
    return "as published"


def _freq(t: str) -> str:
    t = str(t)
    return "Q" if "Q" in t else ("M" if "M" in t else "A")


def _apply_classif(row: dict, code: str, label: str) -> None:
    if not isinstance(code, str) or not code:
        return
    if code.startswith("AGE_"):
        row["age_group_code"] = code
    elif code.startswith("EDU_"):
        row["education_code"] = code
    elif code.startswith(("ECO_", "IND_SECTOR", "INS_SECTOR")):
        row["sector_code"] = code
    elif code.startswith("GEO_COV"):
        row["urban_rural_code"] = {"GEO_COV_NAT": "T", "GEO_COV_URB": "U", "GEO_COV_RUR": "R"}[code]
    elif code.startswith("IFL_NATURE"):
        row["category"] = {"IFL_NATURE_FORMAL": "Formal main job", "IFL_NATURE_INFORMAL": "Informal main job",
                           "IFL_NATURE_TOTAL": "Total"}.get(code, label)
    elif code.startswith("STE_"):
        row["category"] = f"{code}: {str(label).split(': ', 1)[-1]}"
    else:
        row["category"] = f"{code}: {label}"


def parse() -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    frames, inds, issues = [], {}, []
    for f in sorted((RAW / "ilostat").glob("ilo_*_EGY.csv")):
        ind_full = f.name[4:-8]
        if ind_full.startswith(SKIP_PREFIX):
            issues.append({"file": f.name, "issue": "skipped - redundant copy of IMF CPI (IMF loaded directly)"})
            continue
        d = pd.read_csv(f, encoding="utf-8-sig", low_memory=False, dtype={"time": str})
        if d.empty or "obs_value" not in d:
            issues.append({"file": f.name, "issue": "no Egypt observations published"})
            continue
        d.columns = [c.replace(".", "_") for c in d.columns]   # 'source.label' -> 'source_label'
        ind = d["indicator"].iloc[0]
        label = d["indicator_label"].iloc[0]
        fact = target_fact(ind)
        code = "ILO_" + ind
        inds[code] = {"indicator_code": code, "indicator_name": label, "target_fact": fact,
                      "pillar": "Prices & Wages" if fact == "Fact_Wages" else "Labor Market",
                      "category": ind.split("_")[0], "unit": unit_of(label, ind), "source_indicator_code": ind,
                      "definition": f"ILOSTAT indicator {ind}: {label}. National source data (CAPMAS) as compiled by ILOSTAT."}
        rows = []
        for r in d.itertuples(index=False):
            r = r._asdict()
            freq = _freq(r["time"])
            ps, pe = period_bounds(freq, r["time"])
            src_label = str(r.get("source_label") or "")
            row = {"target_fact": fact, "indicator_code": code, "frequency": freq, "period_start": ps, "period_end": pe,
                   "period_label": r["time"], "value": r["obs_value"], "unit": inds[code]["unit"],
                   "source_code": SOURCE_BY_LABEL.get(src_label.split(" - ")[0].strip(), "ILOSTAT_OTHER"),
                   "source_series_ref": str(r["source"]), "source_file": f.name,
                   "gender_code": {"SEX_T": "T", "SEX_M": "M", "SEX_F": "F"}.get(r.get("sex"), "NA"),
                   "currency_code": "EGP" if fact == "Fact_Wages" and "EGP" in inds[code]["unit"] else "NA"}
            _apply_classif(row, r.get("classif1"), r.get("classif1_label"))
            _apply_classif(row, r.get("classif2"), r.get("classif2_label"))
            st = r.get("obs_status_label")
            row["obs_status"] = st if isinstance(st, str) else ""
            notes = [x for x in (r.get("note_indicator_label"), r.get("note_source_label"), r.get("note_classif_label")) if isinstance(x, str)]
            row["notes"] = " | ".join(notes)[:1000]
            rows.append(row)
        frames.append(pd.DataFrame(rows))
    stage = finalize(pd.concat(frames, ignore_index=True))
    return stage, pd.DataFrame(inds.values()), issues
