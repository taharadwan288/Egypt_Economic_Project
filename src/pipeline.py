"""Processing step: raw files -> validated staging frame + cleaned datasets + dimension SQL.

Outputs (data/processed):
  stage_observations.csv.gz   every observation in the common long format (input to the SQL loader)
  clean/<Fact>.csv            one cleaned CSV per fact table (human-readable copy)
  indicators.csv              indicator catalogue (-> dbo.Dim_Indicator)
  parse_issues.csv            what each parser skipped / noted
Reports (data/reports): dq_prechecks.csv, outlier_flags.csv, historical_gaps.csv, wfp_revisions.csv
"""
from __future__ import annotations

import logging

import pandas as pd

from src import dimensions
from src.config import PROCESSED, REPORTS
from src.sources import hdx, ilostat, imf, legacy, worldbank
from src.validate import run_all

log = logging.getLogger("egypt_economic_db")


def process() -> dict:
    PROCESSED.mkdir(parents=True, exist_ok=True); REPORTS.mkdir(parents=True, exist_ok=True)
    gov = hdx.governorates()
    look = hdx.make_lookup(gov)
    frames, inds, issues = [], [], []
    rev = pd.DataFrame()
    steps = {"ilostat": ilostat.parse, "imf": imf.parse, "worldbank_wdi": worldbank.parse_wdi, "worldbank_pip": worldbank.parse_pip,
             "hdx": lambda: hdx.parse(look), "legacy": lambda: legacy.parse(look)}
    for name, fn in steps.items():
        try:
            res = fn()
            if name == "hdx":
                s, i, iss, rev = res
            else:
                s, i, iss = res
            frames.append(s); inds.append(i)
            issues += [{"parser": name, **x} for x in iss]
            log.info("parsed %-14s %8d rows, %3d indicators", name, len(s), len(i))
        except Exception as exc:  # noqa: BLE001 - continue when one source fails
            log.exception("parser %s failed", name)
            issues.append({"parser": name, "file": "", "issue": f"PARSER FAILED: {exc}"})
    stage = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    indicators = pd.concat(inds, ignore_index=True).drop_duplicates("indicator_code")
    # indicators referenced by stage must exist
    missing = set(stage.indicator_code) - set(indicators.indicator_code)
    if missing:
        raise RuntimeError(f"indicators without catalogue entry: {sorted(missing)[:10]}")

    dq, outl, gaps = run_all(stage)
    dq.to_csv(REPORTS / "dq_prechecks.csv", index=False, encoding="utf-8-sig")
    outl.to_csv(REPORTS / "outlier_flags.csv", index=False, encoding="utf-8-sig")
    gaps.to_csv(REPORTS / "historical_gaps.csv", index=False, encoding="utf-8-sig")
    rev.to_csv(REPORTS / "wfp_revisions_vs_legacy.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(issues).to_csv(PROCESSED / "parse_issues.csv", index=False, encoding="utf-8-sig")
    indicators.to_csv(PROCESSED / "indicators.csv", index=False, encoding="utf-8-sig")
    stage.to_csv(PROCESSED / "stage_observations.csv.gz", index=False, encoding="utf-8", compression="gzip")
    clean = PROCESSED / "clean"; clean.mkdir(exist_ok=True)
    for fact, g in stage.groupby("target_fact"):
        g.drop(columns=["target_fact"]).to_csv(clean / f"{fact}.csv", index=False, encoding="utf-8-sig")
    D = dimensions.build(stage, indicators)
    for t, df in D.items():
        df.to_csv(clean / f"{t}.csv", index=False, encoding="utf-8-sig")
    dimensions.write_sql(D)
    log.info("processed %d observations, %d indicators; DQ: %s", len(stage), len(indicators), dq.Result.value_counts().to_dict())
    return {"stage": stage, "indicators": indicators, "dq": dq, "dims": D, "issues": issues, "gaps": gaps}
