"""HDX (Humanitarian Data Exchange) files:
  * cod-ab-egy  -> Dim_Governorate (official EN/AR names + P-codes, CAPMAS-derived, OCHA COD)
  * cod-ps-egy  -> Fact_Population (CAPMAS 2012 population estimate by governorate and sex)
  * WFP food prices -> Fact_Commodity_Prices (only months / rows NOT already in the legacy table)
"""
from __future__ import annotations

import re
from datetime import date

import pandas as pd

from src.config import RAW
from src.sources.legacy import read as legacy_read, wfp_commodity_code
from src.tidy import finalize, month_end

REGION_BY_PREFIX = {"0": "Urban Governorates", "1": "Lower Egypt", "2": "Upper Egypt", "3": "Frontier Governorates"}
HISTORIC = [  # governorates that existed 2008-2011 and appear in CAPMAS migration tables
    {"Governorate_Code": "EG_HLW", "Governorate_Name_EN": "Helwan (former governorate, 2008-2011)", "Governorate_Name_AR": "حلوان (محافظة سابقة)",
     "Region_EN": "Urban Governorates", "Is_National": 0, "Source_Note": "Historic unit, merged back into Cairo in 2011"},
    {"Governorate_Code": "EG_6OC", "Governorate_Name_EN": "6th of October (former governorate, 2008-2011)", "Governorate_Name_AR": "6 أكتوبر (محافظة سابقة)",
     "Region_EN": "Upper Egypt", "Is_National": 0, "Source_Note": "Historic unit, merged back into Giza in 2011"},
]
# alternative spellings seen in other sources -> P-code
ALIASES = {"asyut": "EG25", "assiut": "EG25", "asyout": "EG25", "beheira": "EG18", "behera": "EG18", "faiyum": "EG23", "fayoum": "EG23",
           "kafr el sheikh": "EG15", "kafr el-shikh": "EG15", "kafr el-sheikh": "EG15", "qalyubia": "EG14", "kalyoubia": "EG14",
           "minya": "EG24", "menia": "EG24", "monufia": "EG17", "menoufia": "EG17", "sharqia": "EG13", "sharkia": "EG13",
           "sohag": "EG26", "suhag": "EG26", "6th of october (former governorate)": "EG_6OC", "helwan (former governorate)": "EG_HLW",
           "matruh": "EG33", "marsa matrouh": "EG33"}


def norm_ar(s: str) -> str:
    s = re.sub("[ً-ْ]", "", str(s))           # diacritics
    s = re.sub("[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي").replace("مدينة ", "")
    return re.sub(r"\s+", " ", s).strip()


def governorates() -> pd.DataFrame:
    a = pd.read_excel(RAW / "hdx_population" / "egy_adminboundaries_tabulardata.xlsx", sheet_name="ADM1")
    g = pd.DataFrame({"Governorate_Code": a["ADM1_PCODE"], "Governorate_Name_EN": a["ADM1_EN"], "Governorate_Name_AR": a["ADM1_AR"],
                      "Region_EN": a["ADM1_PCODE"].str[2].map(REGION_BY_PREFIX), "Is_National": 0,
                      "Source_Note": "OCHA COD-AB Egypt (HDX cod-ab-egy), valid from " + a["VALIDON"].astype(str).str[:10]})
    nat = pd.DataFrame([{"Governorate_Code": "EG", "Governorate_Name_EN": "Egypt (national)", "Governorate_Name_AR": "مصر (إجمالي الجمهورية)",
                         "Region_EN": "National", "Is_National": 1, "Source_Note": "National total"}])
    return pd.concat([nat, g.sort_values("Governorate_Code"), pd.DataFrame(HISTORIC)], ignore_index=True)


def make_lookup(gov: pd.DataFrame):
    by_en = {str(r.Governorate_Name_EN).lower(): r.Governorate_Code for r in gov.itertuples()}
    by_ar = {norm_ar(r.Governorate_Name_AR): r.Governorate_Code for r in gov.itertuples() if isinstance(r.Governorate_Name_AR, str)}

    def lookup(en, ar=None):
        k = str(en).strip().lower()
        return by_en.get(k) or ALIASES.get(k) or (by_ar.get(norm_ar(ar)) if ar else None)
    return lookup


def population_2012() -> tuple[pd.DataFrame, dict]:
    p = pd.read_excel(RAW / "hdx_population" / "egypt_population_estimate_compas_2012_v1.1_0_fis_v2.xlsx")
    rows = []
    for r in p.to_dict("records"):
        if not str(r.get("ADM1_PCODE", "")).startswith("EG"):
            continue
        for g, col in (("M", "M_TL"), ("F", "F_TL"), ("T", "T_TL")):
            rows.append({"target_fact": "Fact_Population", "indicator_code": "CAPMAS_POP_ESTIMATE_GOV", "frequency": "A",
                         "period_start": date(2012, 1, 1), "period_end": date(2012, 12, 31), "period_label": "2012",
                         "value": r[col], "unit": "persons", "governorate_code": r["ADM1_PCODE"], "gender_code": g,
                         "source_code": "HDX_COD_PS", "source_file": "egypt_population_estimate_compas_2012_v1.1_0_fis_v2.xlsx",
                         "notes": "CAPMAS 2012 population estimate as distributed by OCHA (COD-PS v1.1)"})
    ind = {"indicator_code": "CAPMAS_POP_ESTIMATE_GOV", "indicator_name": "Population estimate by governorate and sex (CAPMAS)",
           "target_fact": "Fact_Population", "pillar": "Context", "category": "Population", "unit": "persons",
           "source_indicator_code": "COD-PS EGY T_TL/M_TL/F_TL", "definition": "CAPMAS 2012 governorate population estimates published on HDX by OCHA."}
    return pd.DataFrame(rows), {ind["indicator_code"]: ind}


def wfp_new_rows(gov_lookup) -> tuple[pd.DataFrame, list[dict]]:
    """Rows in the fresh WFP download that are not in the legacy table (new months / revisions are reported)."""
    p = RAW / "wfp_hdx" / "wfp_food_prices_egy.csv"
    issues = []
    if not p.exists():
        return pd.DataFrame(), [{"file": p.name, "issue": "not downloaded"}], pd.DataFrame()
    w = pd.read_csv(p, encoding="utf-8-sig")
    w = w[~w["date"].astype(str).str.startswith("#")]                    # drop HXL tag row if present
    w["price"] = pd.to_numeric(w["price"], errors="coerce"); w["usdprice"] = pd.to_numeric(w["usdprice"], errors="coerce")
    leg = legacy_read("fact_wfp_price")
    leg_keys = set(zip(leg.price_date, leg.market, leg.commodity, leg.unit))
    # commodity_std mapping (national/cairo naming harmonised by the legacy pipeline)
    cmap = legacy_read("dim_wfp_commodity").set_index(["commodity", "market_level"])["commodity_std"].to_dict()
    units = {"KG": ("kg", 1.0), "800 G": ("kg", 0.8), "L": ("litre", 1.0), "8 pcs": ("piece", 8.0), "Unit": ("piece", 1.0), "1 piece": ("piece", 1.0)}
    # revision check on overlapping keys
    m = w.merge(leg[["price_date", "market", "commodity", "unit", "price_egp"]], left_on=["date", "market", "commodity", "unit"],
                right_on=["price_date", "market", "commodity", "unit"], how="inner")
    rev = m[(m.price - m.price_egp).abs() > 1e-9]
    issues.append({"file": p.name, "issue": f"{len(m)} rows overlap the legacy table; {len(rev)} have a different price (legacy value kept, "
                                            f"revisions reported in data quality log)"})
    new = w[[k not in leg_keys for k in zip(w.date, w.market, w.commodity, w.unit)]]
    rows = []
    for r in new.to_dict("records"):
        d = pd.Timestamp(r["date"]); y, mo = d.year, d.month
        lvl = "national" if r["market"] == "National Average" else "cairo"
        std = cmap.get((r["commodity"], lvl), r["commodity"])
        ustd, q = units.get(r["unit"], (r["unit"], 1.0))
        gov = gov_lookup(r["admin1"]) if isinstance(r.get("admin1"), str) else None
        base = {"target_fact": "Fact_Commodity_Prices", "frequency": "M", "period_start": date(y, mo, 1), "period_end": month_end(y, mo),
                "period_label": f"{y}-{mo:02d}", "commodity_code": wfp_commodity_code(std), "governorate_code": gov or "EG",
                "market_name": r["market"], "category": f"Retail | quoted unit {r['unit']} | original name {r['commodity']}"[:200],
                "source_code": "WFP_HDX", "source_series_ref": str(r["commodity_id"]), "source_file": p.name,
                "obs_status": f"new_since_legacy; priceflag={r['priceflag']}", "notes": f"price_date={r['date']}; WFP market_id={r['market_id']}"}
        rows.append({**base, "indicator_code": "WFP_RETAIL_PRICE_EGP", "value": r["price"], "unit": f"EGP per {r['unit']}", "currency_code": "EGP"})
        rows.append({**base, "indicator_code": "WFP_RETAIL_PRICE_USD", "value": r["usdprice"], "unit": f"USD per {r['unit']}", "currency_code": "USD"})
        rows.append({**base, "indicator_code": "WFP_RETAIL_PRICE_EGP_STD", "value": r["price"] / q if pd.notna(r["price"]) else None,
                     "unit": f"EGP per {ustd}", "currency_code": "EGP"})
    issues.append({"file": p.name, "issue": f"{len(new)} WFP rows newer than / absent from the legacy table added "
                                            f"({new['date'].min() if len(new) else '-'} .. {new['date'].max() if len(new) else '-'})"})
    return pd.DataFrame(rows), issues, rev


def parse(gov_lookup):
    pop, inds = population_2012()
    wfp, issues, rev = wfp_new_rows(gov_lookup)
    frames = [f for f in (pop, wfp) if not f.empty]
    return finalize(pd.concat(frames, ignore_index=True)), pd.DataFrame(inds.values()), issues, rev
