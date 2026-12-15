"""Declarative list of every automated download, plus the runner.

Only official / verified public endpoints are used. CBE and CAPMAS websites are not
fetched automatically here (see config/source_catalog.json -> manual_sources) because CBE
rejects non-browser clients and CAPMAS serves data through a JavaScript application; their
series are obtained through the IMF / ILO / World Bank, which republish the national data.
"""
from __future__ import annotations

import json
import logging

from src.config import DOWNLOAD_LOG, RAW
from src.http_utils import fetch, http_get

log = logging.getLogger("egypt_economic_db")

# ---------------------------------------------------------------- ILOSTAT (national LFS data from CAPMAS)
ILO_INDICATORS = [
    # labour force / employment / unemployment
    "EAP_TEAP_SEX_AGE_NB_A", "EAP_TEAP_SEX_AGE_NB_Q", "EAP_DWAP_SEX_AGE_RT_A", "EAP_DWAP_SEX_AGE_RT_Q",
    "EAP_DWAP_SEX_GEO_RT_A", "EAP_DWAP_SEX_EDU_RT_A", "EAP_TEAP_SEX_GEO_NB_A",
    "EMP_TEMP_SEX_AGE_NB_A", "EMP_TEMP_SEX_AGE_NB_Q", "EMP_DWAP_SEX_AGE_RT_A", "EMP_TEMP_SEX_GEO_NB_A",
    "EMP_TEMP_SEX_ECO_NB_A", "EMP_TEMP_SEX_ECO_NB_Q", "EMP_TEMP_SEX_INS_NB_A", "EMP_TEMP_SEX_STE_NB_A",
    "UNE_TUNE_SEX_AGE_NB_A", "UNE_TUNE_SEX_AGE_NB_Q", "UNE_DEAP_SEX_AGE_RT_A", "UNE_DEAP_SEX_AGE_RT_Q",
    "UNE_DEAP_SEX_EDU_RT_A", "UNE_DEAP_SEX_EDU_RT_Q", "UNE_DEAP_SEX_GEO_RT_A", "UNE_DEAP_SEX_GEO_RT_Q",
    "UNE_TUNE_SEX_GEO_NB_A", "UNE_TUNE_SEX_EDU_NB_A",
    "LUU_XLU2_SEX_RT_A", "LUU_XLU4_SEX_RT_A", "SDG_0861_SEX_RT_A",
    # informal economy
    "EMP_NIFL_SEX_RT_A", "EMP_NIFL_SEX_NB_A", "EMP_NIFL_SEX_GEO_NB_A", "EMP_NIFL_SEX_AGE_NB_A",
    "EMP_NIFL_SEX_EDU_NB_A", "SDG_0831_SEX_ECO_RT_A", "EMP_TEMP_SEX_IFL_ECO_NB_A", "EMP_TEMP_SEX_IFL_GEO_NB_A",
    # wages / earnings
    "EAR_EMTA_SEX_NB_A", "EAR_EMTA_SEX_NB_Q", "EAR_EMTA_SEX_ECO_NB_A", "EAR_EMTA_SEX_GEO_NB_A",
    "EAR_EMTA_SEX_EDU_NB_A", "EAR_EMTA_SEX_AGE_NB_A", "EAR_EMTM_SEX_NB_A", "EAR_EMTA_SEX_IND_NB_A",
    "EAR_PMTA_SEX_NB_A", "EAR_INEE_NOC_NB_A", "EAR_XTLP_SEX_RT_A", "EAR_EHRA_SEX_NB_A",
    # CPI by COICOP as reported to ILO
    "CPI_XCPI_COI_RT_A", "CPI_NWGT_COI_RT_A",
]

# ---------------------------------------------------------------- World Bank WDI (annual)
WB_INDICATORS = [
    # population
    "SP.POP.TOTL", "SP.POP.TOTL.FE.IN", "SP.POP.TOTL.MA.IN", "SP.URB.TOTL", "SP.RUR.TOTL",
    "SP.URB.TOTL.IN.ZS", "SP.RUR.TOTL.ZS", "EN.POP.DNST", "SP.POP.GROW", "SP.POP.0014.TO", "SP.POP.1564.TO",
    "SP.POP.65UP.TO",
    # poverty / income
    "SI.POV.NAHC", "SI.POV.DDAY", "SI.POV.LMIC", "SI.POV.UMIC", "SI.POV.GINI", "SI.DST.FRST.20", "SI.DST.05TH.20",
    "NY.GDP.PCAP.CD", "NY.GDP.PCAP.KD", "NY.GNP.PCAP.CD", "NE.CON.PRVT.PC.KD", "NE.CON.PRVT.CD",
    # prices, rates, FX
    "FP.CPI.TOTL", "FP.CPI.TOTL.ZG", "NY.GDP.DEFL.KD.ZG", "PA.NUS.FCRF",
    "FR.INR.DPST", "FR.INR.LEND", "FR.INR.RINR", "FR.INR.LNDP",
    # remittances & migration
    "BX.TRF.PWKR.CD.DT", "BX.TRF.PWKR.DT.GD.ZS", "BM.TRF.PWKR.CD.DT", "SM.POP.NETM", "SM.POP.TOTL",
    # labour (modelled ILO, kept for cross-checks)
    "SL.UEM.TOTL.ZS", "SL.UEM.TOTL.MA.ZS", "SL.UEM.TOTL.FE.ZS", "SL.UEM.1524.ZS", "SL.TLF.TOTL.IN",
    "SL.TLF.CACT.ZS", "SL.EMP.VULN.ZS", "SL.EMP.WORK.ZS",
]

# ---------------------------------------------------------------- IMF SDMX 2.1 (republishes CBE / CAPMAS)
IMF_FLOWS = {"CPI": "Consumer Price Index", "ER": "Exchange Rates", "MFS_IR": "MFS Interest Rates",
             "BOP": "Balance of Payments"}

PIP_POVLINES = ["3.0", "4.2", "8.3"]  # 2021 PPP international lines (USD/day)


def _f(url, source_dir, filename, source, dataset, **kw):
    return fetch(url, RAW / source_dir, filename, source=source, dataset=dataset, log_csv=DOWNLOAD_LOG, **kw)


def download_ilostat(use_cache=True):
    out = []
    for ind in ILO_INDICATORS:
        out.append(_f("https://rplumber.ilo.org/data/indicator/", "ilostat", f"ilo_{ind}_EGY.csv", "ILOSTAT",
                      f"ILOSTAT {ind} (Egypt)", params={"id": ind, "ref_area": "EGY", "timefrom": "2000",
                                                         "format": ".csv", "type": "both", "lang": "en"},
                      page_url=f"https://ilostat.ilo.org/data/ (indicator {ind})", expect=b'"ref_area', use_cache=use_cache))
    out.append(_f("https://rplumber.ilo.org/metadata/toc/indicator/", "ilostat", "ilo_toc_indicator.csv", "ILOSTAT",
                  "ILOSTAT indicator catalogue", params={"lang": "en", "format": ".csv"}, use_cache=use_cache))
    return out


def download_worldbank(use_cache=True):
    out = []
    for code in WB_INDICATORS:
        out.append(_f(f"https://api.worldbank.org/v2/country/EGY/indicator/{code}", "worldbank", f"wdi_{code}.json",
                      "World Bank WDI", f"WDI {code} (Egypt)", params={"format": "json", "per_page": "200", "date": "1990:2026"},
                      page_url=f"https://data.worldbank.org/indicator/{code}?locations=EG", expect=b"[", use_cache=use_cache))
    return out


def download_pip(use_cache=True):
    out = []
    for pl in PIP_POVLINES:
        out.append(_f("https://api.worldbank.org/pip/v1/pip", "wb_pip", f"pip_EGY_povline_{pl}.json", "World Bank PIP",
                      f"Poverty and Inequality Platform, Egypt, ${pl}/day (2021 PPP)",
                      params={"country": "EGY", "year": "all", "povline": pl, "fill_gaps": "false", "format": "json"},
                      page_url="https://pip.worldbank.org/country-profiles/EGY", expect=b"[", use_cache=use_cache))
    return out


def download_imf(use_cache=True):
    out = []
    for flow, name in IMF_FLOWS.items():
        out.append(_f(f"https://api.imf.org/external/sdmx/2.1/data/IMF.STA,{flow}/EGY", "imf", f"imf_{flow}_EGY.xml",
                      "IMF", f"IMF {name} ({flow}) - Egypt", params={"startPeriod": "2000"},
                      page_url=f"https://data.imf.org/ (dataflow IMF.STA:{flow})", expect=b"<?xml", use_cache=use_cache))
        out.append(_f(f"https://api.imf.org/external/sdmx/2.1/dataflow/IMF.STA/{flow}/latest", "imf", f"imf_{flow}_structure.xml",
                      "IMF", f"IMF {flow} structure (codelists)", params={"references": "all"}, expect=b"<?xml", use_cache=use_cache))
    return out


def _hdx_resources(package_id: str) -> list[dict]:
    r = http_get("https://data.humdata.org/api/3/action/package_show", params={"id": package_id}, timeout=60)
    r.raise_for_status()
    return r.json()["result"]["resources"]


def download_hdx(use_cache=True):
    out = []
    wanted = {
        "wfp-food-prices-for-egypt": ("wfp_hdx", lambda r: r["format"].upper() == "CSV" and
                                      ("wfp_food_prices_egy" in r["url"].lower() or "wfp_markets_egy" in r["url"].lower()), "WFP / HDX"),
        "cod-ps-egy": ("hdx_population", lambda r: r["format"].upper() in ("XLSX", "CSV"), "OCHA / HDX (CAPMAS estimates)"),
        "cod-ab-egy": ("hdx_population", lambda r: r["format"].upper() == "XLSX", "OCHA / HDX (CAPMAS boundaries)"),
    }
    for pkg, (folder, keep, src) in wanted.items():
        try:
            res = [r for r in _hdx_resources(pkg) if keep(r)]
        except Exception as exc:  # noqa: BLE001
            log.warning("HDX package %s metadata failed: %s", pkg, exc)
            continue
        for r in res:
            fn = r["url"].split("/")[-1].split("?")[0] or f"{pkg}.bin"
            out.append(_f(r["url"], folder, fn, src, f"{pkg}: {r['name']}", page_url=f"https://data.humdata.org/dataset/{pkg}",
                          meta={"publication_date": r.get("last_modified", "")}, use_cache=use_cache))
    return out


def download_undesa(use_cache=True):
    base = "https://www.un.org/development/desa/pd/sites/www.un.org.development.desa.pd/files/"
    page = "https://www.un.org/development/desa/pd/content/international-migrant-stock"
    out = []
    for fn in ["undesa_pd_2024_ims_stock_by_sex_destination_and_origin.xlsx",
               "undesa_pd_2024_ims_stock_by_sex_and_origin.xlsx"]:
        out.append(_f(base + fn, "undesa", fn, "UN DESA Population Division",
                      "International Migrant Stock 2024", page_url=page, expect=b"PK", use_cache=use_cache))
    return out


# UN DESA (un.org) answered HTTP 403 to this automated client on 2026-11-29; it is therefore a MANUAL source
# (see config/source_catalog.json). download_undesa() is kept for reference / `--only undesa` retries,
# and the parser picks the files up automatically once they are saved in data/raw/undesa/.
ALL = {"ilostat": download_ilostat, "worldbank": download_worldbank, "wb_pip": download_pip,
       "imf": download_imf, "hdx": download_hdx}
OPTIONAL = {"undesa": download_undesa}


def run_all(use_cache=True, only: list[str] | None = None) -> list[dict]:
    results = []
    for name, fn in {**ALL, **OPTIONAL}.items():
        if (only and name not in only) or (not only and name in OPTIONAL):
            continue
        log.info("downloading %s ...", name)
        try:
            res = fn(use_cache=use_cache)
        except Exception as exc:  # noqa: BLE001 - continue when one source fails
            log.error("source %s failed entirely: %s", name, exc)
            res = [{"source": name, "status": "failed", "error": str(exc)}]
        ok = sum(r.get("status") in ("downloaded", "unchanged", "updated") for r in res)
        log.info("  %s: %d/%d files OK", name, ok, len(res))
        results.extend(res)
    (RAW.parent / "reports").mkdir(parents=True, exist_ok=True)
    (RAW.parent / "reports" / "last_download_run.json").write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    return results
