"""World Bank WDI API + Poverty and Inequality Platform (PIP) -> several facts.

WDI is used for annual context series (population, poverty, prices, rates, remittances, migration,
modelled labour). PIP gives survey-year poverty headcounts, Gini, mean/median welfare and deciles
from Egypt's HIECS household surveys (CAPMAS) harmonised by the World Bank.
"""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

from src.config import RAW
from src.tidy import finalize

# code -> (fact, pillar, dims)
WB_MAP = {
    "SP.POP.TOTL": ("Fact_Population", {}), "SP.POP.TOTL.FE.IN": ("Fact_Population", {"gender_code": "F"}),
    "SP.POP.TOTL.MA.IN": ("Fact_Population", {"gender_code": "M"}), "SP.URB.TOTL": ("Fact_Population", {"urban_rural_code": "U"}),
    "SP.RUR.TOTL": ("Fact_Population", {"urban_rural_code": "R"}), "SP.URB.TOTL.IN.ZS": ("Fact_Population", {"urban_rural_code": "U"}),
    "SP.RUR.TOTL.ZS": ("Fact_Population", {"urban_rural_code": "R"}), "EN.POP.DNST": ("Fact_Population", {}),
    "SP.POP.GROW": ("Fact_Population", {}), "SP.POP.0014.TO": ("Fact_Population", {"age_group_code": "WB_Y00-14"}),
    "SP.POP.1564.TO": ("Fact_Population", {"age_group_code": "WB_Y15-64"}), "SP.POP.65UP.TO": ("Fact_Population", {"age_group_code": "WB_YGE65"}),
    "SI.POV.NAHC": ("Fact_Poverty", {}), "SI.POV.DDAY": ("Fact_Poverty", {}), "SI.POV.LMIC": ("Fact_Poverty", {}),
    "SI.POV.UMIC": ("Fact_Poverty", {}), "SI.POV.GINI": ("Fact_Poverty", {}), "SI.DST.FRST.20": ("Fact_Poverty", {}),
    "SI.DST.05TH.20": ("Fact_Poverty", {}), "NY.GDP.PCAP.CD": ("Fact_Poverty", {}), "NY.GDP.PCAP.KD": ("Fact_Poverty", {}),
    "NY.GNP.PCAP.CD": ("Fact_Poverty", {}), "NE.CON.PRVT.PC.KD": ("Fact_Poverty", {}), "NE.CON.PRVT.CD": ("Fact_Poverty", {}),
    "FP.CPI.TOTL": ("Fact_Inflation", {"expenditure_code": "CP00", "cpi_base_year": "2010"}),
    "FP.CPI.TOTL.ZG": ("Fact_Inflation", {"expenditure_code": "CP00"}), "NY.GDP.DEFL.KD.ZG": ("Fact_Inflation", {}),
    "PA.NUS.FCRF": ("Fact_Exchange_Rates", {"currency_code": "USD", "rate_type": "PERIOD_AVG"}),
    "FR.INR.DPST": ("Fact_Interest_Rates", {"currency_code": "EGP", "rate_type": "PERIOD"}),
    "FR.INR.LEND": ("Fact_Interest_Rates", {"currency_code": "EGP", "rate_type": "PERIOD"}),
    "FR.INR.RINR": ("Fact_Interest_Rates", {"currency_code": "EGP", "rate_type": "PERIOD"}),
    "FR.INR.LNDP": ("Fact_Interest_Rates", {"currency_code": "EGP", "rate_type": "PERIOD"}),
    "BX.TRF.PWKR.CD.DT": ("Fact_Remittances", {"currency_code": "USD", "category": "Credit (inflow)"}),
    "BX.TRF.PWKR.DT.GD.ZS": ("Fact_Remittances", {"category": "Credit (inflow)"}),
    "BM.TRF.PWKR.CD.DT": ("Fact_Remittances", {"currency_code": "USD", "category": "Debit (outflow)"}),
    "SM.POP.NETM": ("Fact_Migration", {"country_iso3": "WLD"}), "SM.POP.TOTL": ("Fact_Migration", {"country_iso3": "WLD"}),
    "SL.UEM.TOTL.ZS": ("Fact_Labor_Force", {"gender_code": "T"}), "SL.UEM.TOTL.MA.ZS": ("Fact_Labor_Force", {"gender_code": "M"}),
    "SL.UEM.TOTL.FE.ZS": ("Fact_Labor_Force", {"gender_code": "F"}),
    "SL.UEM.1524.ZS": ("Fact_Labor_Force", {"gender_code": "T", "age_group_code": "AGE_YTHADULT_Y15-24"}),
    "SL.TLF.TOTL.IN": ("Fact_Labor_Force", {}), "SL.TLF.CACT.ZS": ("Fact_Labor_Force", {"gender_code": "T"}),
    "SL.EMP.VULN.ZS": ("Fact_Labor_Force", {"gender_code": "T"}), "SL.EMP.WORK.ZS": ("Fact_Labor_Force", {"gender_code": "T"}),
}
PILLAR = {"Fact_Population": "Context", "Fact_Poverty": "Prices & Wages", "Fact_Inflation": "Prices & Wages",
          "Fact_Exchange_Rates": "Prices & Wages", "Fact_Interest_Rates": "Prices & Wages", "Fact_Remittances": "Migration",
          "Fact_Migration": "Migration", "Fact_Labor_Force": "Labor Market"}


def _unit(name: str) -> str:
    n = name.lower()
    for k, v in [("(% of", "percent"), ("(%)", "percent"), ("annual %", "percent"), ("current us$", "current USD"),
                 ("constant 2015 us$", "constant 2015 USD"), ("lcu per us$", "EGP per USD"), ("people per sq. km", "persons per km2"),
                 ("(2010 = 100)", "index 2010=100"), ("2021 ppp", "percent"), ("gini", "index 0-100")]:
        if k in n:
            return v
    return "persons" if ("population" in n or "labor force, total" in n or "migrant" in n or "migration" in n) else "as published"


def parse_wdi() -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    rows, inds, issues = [], {}, []
    for code, (fact, dims) in WB_MAP.items():
        p = RAW / "worldbank" / f"wdi_{code}.json"
        if not p.exists():
            issues.append({"file": p.name, "issue": "not downloaded"}); continue
        js = json.loads(p.read_text(encoding="utf-8"))
        if len(js) < 2 or not js[1]:
            issues.append({"file": p.name, "issue": "API returned no observations"}); continue
        name = js[1][0]["indicator"]["value"]
        ic = "WB_" + code.replace(".", "_")
        unit = _unit(name)
        inds[ic] = {"indicator_code": ic, "indicator_name": name, "target_fact": fact, "pillar": PILLAR[fact],
                    "category": code.split(".")[0], "unit": unit, "source_indicator_code": code,
                    "definition": f"World Bank WDI {code}: {name}."}
        for o in js[1]:
            if o["value"] is None:
                continue
            y = int(o["date"])
            rows.append({"target_fact": fact, "indicator_code": ic, "frequency": "A", "period_start": date(y, 1, 1),
                         "period_end": date(y, 12, 31), "period_label": o["date"], "value": o["value"], "unit": unit,
                         "source_code": "WB_WDI", "source_series_ref": code, "source_file": p.name,
                         "obs_status": o.get("obs_status") or "", **dims})
    return finalize(pd.DataFrame(rows)), pd.DataFrame(inds.values()), issues


PIP_MEASURES = {  # field -> (indicator code, name, unit, depends_on_poverty_line)
    "headcount": ("PIP_POVERTY_HEADCOUNT", "Poverty headcount ratio at international poverty line (share of population)", "percent", True),
    "poverty_gap": ("PIP_POVERTY_GAP", "Poverty gap at international poverty line", "percent", True),
    "poverty_severity": ("PIP_POVERTY_SEVERITY", "Poverty severity (squared poverty gap)", "percent", True),
    "gini": ("PIP_GINI", "Gini index of household welfare (consumption)", "index 0-100", False),
    "mean": ("PIP_MEAN_WELFARE", "Mean daily household welfare per capita (2021 PPP USD/day)", "2021 PPP USD per day", False),
    "median": ("PIP_MEDIAN_WELFARE", "Median daily household welfare per capita (2021 PPP USD/day)", "2021 PPP USD per day", False),
    "mld": ("PIP_MLD", "Mean log deviation (inequality)", "index", False),
    "polarization": ("PIP_POLARIZATION", "Polarization index", "index", False),
    **{f"decile{i}": (f"PIP_DECILE_{i:02d}_SHARE", f"Welfare share held by decile {i}", "share (0-1)", False) for i in range(1, 11)},
}


def parse_pip() -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    rows, inds, issues = [], {}, []
    files = sorted((RAW / "wb_pip").glob("pip_EGY_povline_*.json"))
    for n, p in enumerate(files):
        data = json.loads(p.read_text(encoding="utf-8"))
        for o in data:
            ur = {"national": "T", "urban": "U", "rural": "R"}.get(str(o.get("reporting_level", "")).lower(), "NA")
            y = int(o["reporting_year"])
            pl = float(o["poverty_line"])
            for fld, (ic, name, unit, by_line) in PIP_MEASURES.items():
                if not by_line and n > 0:
                    continue  # line-independent measures taken from the first file only (identical in all)
                v = o.get(fld)
                if v is None:
                    continue
                if fld in ("headcount", "poverty_gap", "poverty_severity"):
                    v = float(v) * 100.0
                inds.setdefault(ic, {"indicator_code": ic, "indicator_name": name, "target_fact": "Fact_Poverty",
                                     "pillar": "Prices & Wages", "category": "Poverty & inequality (household survey)",
                                     "unit": unit, "source_indicator_code": f"PIP:{fld}",
                                     "definition": f"World Bank Poverty and Inequality Platform, field '{fld}', Egypt HIECS surveys (CAPMAS)."})
                rows.append({"target_fact": "Fact_Poverty", "indicator_code": ic, "frequency": "A",
                             "period_start": date(y, 1, 1), "period_end": date(y, 12, 31), "period_label": str(o.get("survey_year", y)),
                             "value": v, "unit": unit, "urban_rural_code": ur,
                             "category": f"${pl:.2f}/day (2021 PPP)" if by_line else "",
                             "source_code": "WB_PIP", "source_series_ref": f"{o.get('welfare_type')}|{o.get('survey_acronym', '')}",
                             "source_file": p.name,
                             "notes": f"survey_year={o.get('survey_year')}; welfare_type={o.get('welfare_type')}; "
                                      f"survey_comparability={o.get('survey_comparability')}; ppp_version={o.get('ppp_version', '')}"})
    if not rows:
        issues.append({"file": "wb_pip", "issue": "no PIP observations"})
        return pd.DataFrame(), pd.DataFrame(), issues
    return finalize(pd.DataFrame(rows)), pd.DataFrame(inds.values()), issues
