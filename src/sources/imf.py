"""IMF SDMX (api.imf.org) -> Fact_Inflation (CPI), Fact_Exchange_Rates (ER),
Fact_Interest_Rates (MFS_IR), Fact_Remittances (BOP personal transfers / workers' remittances).

The IMF datasets republish data reported by the Central Bank of Egypt (FX, interest rates, BOP)
and CAPMAS (CPI). Labels come from the IMF codelists downloaded next to the data.
"""
from __future__ import annotations

import pandas as pd
from lxml import etree

from src.config import RAW
from src.tidy import finalize, period_bounds

FOLDER = RAW / "imf"
DROP_ATTR = {"ACCESS_SHARING_LEVEL", "SECURITY_CLASSIFICATION"}


def codelists(flow: str) -> dict[str, str]:
    """{code: english name} merged over all codelists of the flow structure file."""
    p = FOLDER / f"imf_{flow}_structure.xml"
    out = {}
    if not p.exists():
        return out
    root = etree.parse(str(p)).getroot()
    for cl in root.iter():
        if etree.QName(cl).localname != "Codelist":
            continue
        for c in cl:
            if etree.QName(c).localname != "Code":
                continue
            names = [n for n in c if etree.QName(n).localname == "Name"]
            en = [n.text for n in names if n.get("{http://www.w3.org/XML/1998/namespace}lang") == "en"] or [n.text for n in names]
            out.setdefault(c.get("id"), en[0] if en else c.get("id"))
    return out


def read_series(flow: str) -> pd.DataFrame:
    p = FOLDER / f"imf_{flow}_EGY.xml"
    root = etree.parse(str(p)).getroot()
    recs = []
    for s in root.iter():
        if etree.QName(s).localname != "Series":
            continue
        a = {k: v for k, v in s.attrib.items() if k not in DROP_ATTR}
        for o in s:
            if etree.QName(o).localname != "Obs":
                continue
            v = o.get("OBS_VALUE")
            if v in (None, "", "NaN"):
                continue
            recs.append({**a, "TIME_PERIOD": o.get("TIME_PERIOD"), "OBS_VALUE": v,
                         **{f"OBS_{k}": val for k, val in o.attrib.items() if k not in ("TIME_PERIOD", "OBS_VALUE")}})
    return pd.DataFrame(recs)


def _period(row) -> tuple:
    f = {"A": "A", "Q": "Q", "M": "M", "D": "D"}[row["FREQUENCY"]]
    lab = row["TIME_PERIOD"]
    ps, pe = period_bounds(f, lab.replace("-M", "-").replace("-Q", "Q"))
    return f, ps, pe, lab


def _scale_note(row) -> str:
    sc = row.get("SCALE") or row.get("UNIT_MULT")
    return f"IMF SCALE={sc}" if isinstance(sc, str) and sc not in ("", "0") else ""


def parse() -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    frames, inds, issues = [], {}, []

    # ------------------------------------------------------------------ CPI
    cl = codelists("CPI")
    d = read_series("CPI")
    rows = []
    for r in d.to_dict("records"):
        tr = r["TYPE_OF_TRANSFORMATION"]
        code = f"IMF_CPI_{tr}"
        inds.setdefault(code, {"indicator_code": code, "indicator_name": f"Consumer price index - {cl.get(tr, tr)}",
                               "target_fact": "Fact_Inflation", "pillar": "Prices & Wages", "category": "CPI",
                               "unit": "index" if tr.endswith("IX") else ("percent" if "PCH" in tr or "_PT" in tr else cl.get(tr, tr)),
                               "source_indicator_code": f"IMF.STA:CPI {r['INDEX_TYPE']}.*.{tr}",
                               "definition": f"IMF CPI dataset, transformation {tr} ({cl.get(tr, tr)}). Egypt CPI compiled by CAPMAS, reported to IMF."})
        f, ps, pe, lab = _period(r)
        coicop = r["COICOP_1999"]
        rows.append({"target_fact": "Fact_Inflation", "indicator_code": code, "frequency": f, "period_start": ps, "period_end": pe,
                     "period_label": lab, "value": r["OBS_VALUE"], "unit": inds[code]["unit"],
                     "expenditure_code": "CP00" if coicop == "_T" else coicop,
                     "cpi_base_year": str(r.get("COMMON_REFERENCE_PERIOD", "") or "").replace("A", "") if tr.endswith("IX") else "",
                     "source_code": "IMF_CPI", "source_series_ref": f"{r['INDEX_TYPE']}.{coicop}.{tr}.{r['FREQUENCY']}",
                     "source_file": "imf_CPI_EGY.xml", "obs_status": r.get("OBS_STATUS", "") or "",
                     "notes": " ".join(x for x in [_scale_note(r), (r.get("COMMENT") or "")[:600]] if x)})
    frames.append(pd.DataFrame(rows))

    # ------------------------------------------------------------------ Exchange rates (EGP per foreign unit only)
    cl = codelists("ER")
    d = read_series("ER")
    rows = []
    for r in d.to_dict("records"):
        ind = r["INDICATOR"]
        if not ind.startswith("XDC_") or ind == "XDC_ECU":
            continue  # inverse quotes (USD per EGP) are redundant; ECU has a single 2016 observation
        ccy = ind.split("_")[1]
        typ = r["TYPE_OF_TRANSFORMATION"]
        code = f"IMF_ER_{typ}"
        inds.setdefault(code, {"indicator_code": code, "indicator_name": f"Official exchange rate, EGP per unit of foreign currency - {cl.get(typ, typ)}",
                               "target_fact": "Fact_Exchange_Rates", "pillar": "Prices & Wages", "category": "Exchange rate",
                               "unit": "EGP per unit of foreign currency", "source_indicator_code": f"IMF.STA:ER XDC_*.{typ}",
                               "definition": "IMF Exchange Rates dataset (official rates reported by the Central Bank of Egypt). "
                                             "PA_RT = period average, EOP_RT = end of period."})
        f, ps, pe, lab = _period(r)
        rows.append({"target_fact": "Fact_Exchange_Rates", "indicator_code": code, "frequency": f, "period_start": ps, "period_end": pe,
                     "period_label": lab, "value": r["OBS_VALUE"], "unit": f"EGP per 1 {ccy}", "currency_code": ccy,
                     "rate_type": "PERIOD_AVG" if typ == "PA_RT" else ("END_PERIOD" if typ == "EOP_RT" else typ),
                     "source_code": "IMF_ER", "source_series_ref": f"{ind}.{typ}.{r['FREQUENCY']}", "source_file": "imf_ER_EGY.xml",
                     "notes": _scale_note(r)})
    frames.append(pd.DataFrame(rows))

    # ------------------------------------------------------------------ Interest rates
    cl = codelists("MFS_IR")
    d = read_series("MFS_IR")
    rows = []
    for r in d.to_dict("records"):
        ind = r["INDICATOR"]
        code = "IMF_IR_" + ind.replace("_RT_PT_A_PT", "")
        inds.setdefault(code, {"indicator_code": code, "indicator_name": cl.get(ind, ind), "target_fact": "Fact_Interest_Rates",
                               "pillar": "Prices & Wages", "category": "Interest rate", "unit": "percent per annum",
                               "source_indicator_code": f"IMF.STA:MFS_IR {ind}",
                               "definition": f"IMF Monetary & Financial Statistics, interest rates: {cl.get(ind, ind)} (reported by the Central Bank of Egypt)."})
        f, ps, pe, lab = _period(r)
        rows.append({"target_fact": "Fact_Interest_Rates", "indicator_code": code, "frequency": f, "period_start": ps, "period_end": pe,
                     "period_label": lab, "value": r["OBS_VALUE"], "unit": "percent per annum", "currency_code": "EGP",
                     "rate_type": "PERIOD", "source_code": "IMF_MFS_IR", "source_series_ref": f"{ind}.{r['FREQUENCY']}",
                     "source_file": "imf_MFS_IR_EGY.xml", "notes": _scale_note(r)})
    frames.append(pd.DataFrame(rows))

    # ------------------------------------------------------------------ BOP remittances
    cl = codelists("BOP")
    d = read_series("BOP")
    keep = {"D752W_S1W", "D752_S1W", "D1"}
    rows = []
    if not d.empty:
        d = d[d["INDICATOR"].isin(keep)]
    for r in d.to_dict("records"):
        ind, entry = r["INDICATOR"], r["BOP_ACCOUNTING_ENTRY"]
        code = f"IMF_BOP_{ind}_{entry}"
        base = ind.split("_")[0]
        inds.setdefault(code, {"indicator_code": code, "indicator_name": f"{cl.get(base, base)} - {cl.get(entry, entry)}",
                               "target_fact": "Fact_Remittances", "pillar": "Migration", "category": "Balance of payments",
                               "unit": "USD", "source_indicator_code": f"IMF.STA:BOP {entry}.{ind}",
                               "definition": f"IMF Balance of Payments (BPM6) for Egypt as reported by the Central Bank of Egypt: "
                                             f"{cl.get(base, base)}, {cl.get(entry, entry)}. Calendar periods as published by the IMF."})
        f, ps, pe, lab = _period(r)
        # The IMF SDMX API returns OBS_VALUE in base units; SCALE (=6) is only the recommended display scale.
        # Verified: 2023 personal transfers credit = 19,532,100,000 (= USD 19.5 bn, matches World Bank).
        unit = "USD"
        inds[code]["unit"] = unit
        rows.append({"target_fact": "Fact_Remittances", "indicator_code": code, "frequency": f, "period_start": ps, "period_end": pe,
                     "period_label": lab, "value": r["OBS_VALUE"], "unit": unit, "currency_code": "USD",
                     "category": {"CD_T": "Credit (inflow)", "DB_T": "Debit (outflow)", "NETCD_T": "Net (credit - debit)"}.get(entry, entry),
                     "source_code": "IMF_BOP", "source_series_ref": f"{entry}.{ind}.{r['UNIT'] if 'UNIT' in r else ''}.{r['FREQUENCY']}",
                     "source_file": "imf_BOP_EGY.xml", "notes": "values in USD (IMF display SCALE=6 not applied)"})
    frames.append(pd.DataFrame(rows))
    stage = finalize(pd.concat([f for f in frames if not f.empty], ignore_index=True))
    return stage, pd.DataFrame(inds.values()), issues
