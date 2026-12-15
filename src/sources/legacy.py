"""Existing cleaned project data (egypt_economic_gap.db, built by clean_pipeline.py) -> facts.

Nothing is recomputed: values are carried over exactly; the legacy pipeline's quality flags are
kept in Obs_Status / Notes. Tables that are not observation-level (marts, dq logs, dictionaries)
are copied verbatim to staging.legacy_* by the loader instead.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date

import pandas as pd

from src.config import LEGACY_SQLITE
from src.tidy import finalize, month_end, period_bounds

FILE = LEGACY_SQLITE.name


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(s)).strip("_").upper()[:70]


def wfp_commodity_code(name: str) -> str:
    return "WFP_" + slug(name)


def read(table: str) -> pd.DataFrame:
    with sqlite3.connect(LEGACY_SQLITE) as con:
        return pd.read_sql(f'SELECT * FROM "{table}"', con)


def list_tables() -> list[str]:
    with sqlite3.connect(LEGACY_SQLITE) as con:
        return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def _fx() -> tuple[pd.DataFrame, dict]:
    h = read("fact_fx_daily")
    rows = []
    for r in h.to_dict("records"):
        d = pd.Timestamp(r["rate_date"]).date()
        per = f"{int(r['units_per_quote'])} {r['currency_code']}" if r["units_per_quote"] != 1 else f"1 {r['currency_code']}"
        for rt, col in (("BUY", "buy_rate"), ("SELL", "sell_rate"), ("AVERAGE", "avg_rate")):
            rows.append({"target_fact": "Fact_Exchange_Rates", "indicator_code": "CBE_FX_OFFICIAL_RATE", "frequency": "D",
                         "period_start": d, "period_end": d, "period_label": r["rate_date"], "value": r[col],
                         "unit": f"EGP per {per}", "currency_code": r["currency_code"], "rate_type": rt,
                         "source_code": "LEGACY_CBE_FX", "source_file": FILE + ":fact_fx_daily",
                         "obs_status": "level_shift" if r["is_level_shift"] == 1 else "",
                         "notes": f"daily_change_pct={r['daily_change_pct']}" if rt == "AVERAGE" and pd.notna(r["daily_change_pct"]) else ""})
    ind = {"indicator_code": "CBE_FX_OFFICIAL_RATE", "indicator_name": "Central Bank of Egypt official exchange rate (buy / sell / average)",
           "target_fact": "Fact_Exchange_Rates", "pillar": "Prices & Wages", "category": "Exchange rate",
           "unit": "EGP per quoted unit (JPY quoted per 100)", "source_indicator_code": "CBE_Historical_Data_EN.xlsx",
           "definition": "Daily CBE rates 2024-01-02 onward, carried over from the original project (fact_fx_daily). Rate_Type = BUY | SELL | AVERAGE."}
    return pd.DataFrame(rows), {ind["indicator_code"]: ind}


def _wfp() -> tuple[pd.DataFrame, dict]:
    w = read("fact_wfp_price")
    rows, inds = [], {}
    defs = {
        "WFP_RETAIL_PRICE_EGP": ("WFP retail food price, EGP per quoted unit", "price_egp", lambda r: f"EGP per {r['unit']}", 0),
        "WFP_RETAIL_PRICE_USD": ("WFP retail food price converted by WFP, USD per quoted unit", "price_usd", lambda r: f"USD per {r['unit']}", 0),
        "WFP_RETAIL_PRICE_EGP_STD": ("WFP retail food price, EGP per standard unit (kg / litre / piece)", "price_per_std_unit",
                                     lambda r: f"EGP per {r['unit_std']}", 1),
    }
    for code, (name, _c, _u, der) in defs.items():
        inds[code] = {"indicator_code": code, "indicator_name": name, "target_fact": "Fact_Commodity_Prices", "pillar": "Prices & Wages",
                      "category": "Retail food prices", "unit": "EGP or USD per unit (see row Unit)", "source_indicator_code": "WFP HDX wfp_food_prices_egy",
                      "definition": "WFP Market Monitor retail prices (HDX). Analyse rows with Obs_Status starting 'primary' for one continuous series.",
                      "is_derived": der, "derivation_method": "price_egp / unit_qty (800 G oil -> per kg, 8 pcs -> per piece)" if der else None}
    for r in w.to_dict("records"):
        y, m = int(r["year"]), int(r["month"])
        gov = "EG01" if r.get("admin1") == "Cairo" else "EG"
        for code, (_n, col, unitf, _d) in defs.items():
            v = r[col]
            if v is None or pd.isna(v):
                continue
            rows.append({"target_fact": "Fact_Commodity_Prices", "indicator_code": code, "frequency": "M",
                         "period_start": date(y, m, 1), "period_end": month_end(y, m), "period_label": r["ym"], "value": v,
                         "unit": unitf(r), "commodity_code": wfp_commodity_code(r["commodity_std"]), "governorate_code": gov,
                         "currency_code": "USD" if code.endswith("USD") else "EGP", "market_name": r["market"],
                         "category": f"Retail | quoted unit {r['unit']} | original name {r['commodity']}"[:200],
                         "source_code": "LEGACY_WFP", "source_series_ref": str(r["commodity_id"]),
                         "source_file": FILE + ":fact_wfp_price",
                         "obs_status": ("primary" if r["is_primary"] == 1 else "secondary") + (f"; {r['dq_flag']}" if r.get("dq_flag") else ""),
                         "notes": f"price_date={r['price_date']}"})
    return pd.DataFrame(rows), inds


def _fao() -> tuple[pd.DataFrame, dict]:
    f = read("fact_fao_producer_price")
    rows = []
    defs = {"FAO_PRODUCER_PRICE_EGP_T": ("price_lcu_per_tonne", "EGP per tonne", "EGP"),
            "FAO_PRODUCER_PRICE_USD_T": ("price_usd_per_tonne", "USD per tonne", "USD"),
            "FAO_PRODUCER_PRICE_INDEX": ("ppi_2014_16_100", "index 2014-2016=100", "NA")}
    inds = {c: {"indicator_code": c, "indicator_name": f"FAOSTAT producer price - {u}", "target_fact": "Fact_Commodity_Prices",
                "pillar": "Prices & Wages", "category": "Producer (farm-gate) prices", "unit": u, "source_indicator_code": "FAOSTAT PP",
                "definition": "FAOSTAT producer prices for Egypt. WARNING: structural break 2018->2019 (basis_period in Notes); "
                              "do not compute growth across it."} for c, (_col, u, _cc) in defs.items()}
    for r in f.to_dict("records"):
        y = int(r["year"])
        if r["period_type"] == "monthly" and pd.notna(r["month"]):
            m = int(r["month"]); freq, ps, pe, lab = "M", date(y, m, 1), month_end(y, m), r["ym"]
        else:
            freq, ps, pe, lab = "A", date(y, 1, 1), date(y, 12, 31), str(y)
        for code, (col, unit, ccy) in defs.items():
            v = r[col]
            if v is None or pd.isna(v):
                continue
            rows.append({"target_fact": "Fact_Commodity_Prices", "indicator_code": code, "frequency": freq, "period_start": ps,
                         "period_end": pe, "period_label": lab, "value": v, "unit": unit, "commodity_code": f"FAO_{int(r['item_code'])}",
                         "currency_code": ccy, "market_name": "Producer (farm-gate)", "category": "Producer price",
                         "source_code": "LEGACY_FAOSTAT", "source_file": FILE + ":fact_fao_producer_price",
                         "obs_status": str(r.get("price_flag_desc") or ""), "notes": f"basis_period={r.get('basis_period')}"})
    return pd.DataFrame(rows), inds


def _migration(gov_lookup) -> tuple[pd.DataFrame, dict]:
    m = read("fact_migration")
    di = read("dim_migration_indicator")
    inds = {}
    for r in di.to_dict("records"):
        code = f"CAPMAS_MIG_{int(r['indicator_id'])}"
        inds[code] = {"indicator_code": code, "indicator_name": r["indicator_en"][:400], "target_fact": "Fact_Migration",
                      "pillar": "Migration", "category": f"{r['dataset']} | {r['population']}",
                      "unit": "percent" if r["measure"] == "percent_change" else "persons / permits (count)",
                      "source_indicator_code": str(int(r["indicator_id"])),
                      "definition": f"CAPMAS migration indicator {int(r['indicator_id'])} ({r['indicator_ar']}). dataset={r['dataset']}, "
                                    f"flow={r['flow']}, population basis={r['population_basis']}, breakdown={r['dimension']}. "
                                    "Never sum across population bases; use Is_Additive flag in Notes."}
    # indicators present in fact_migration but absent from dim_migration_indicator (work permits, foreign workers)
    extra = m[~m.indicator_id.isin(di.indicator_id)].groupby("indicator_id").agg(
        dataset=("dataset", "first"), flow=("flow", "first"), direction=("direction", "first"), population=("population", "first"),
        dimension=("dimension", "first"), measure=("measure", "first")).reset_index()
    for r in extra.to_dict("records"):
        code = f"CAPMAS_MIG_{int(r['indicator_id'])}"
        inds[code] = {"indicator_code": code,
                      "indicator_name": f"CAPMAS {r['dataset'].replace('_', ' ')} ({r['direction']}) - {r['population']} by {r['dimension']}"[:400],
                      "target_fact": "Fact_Migration", "pillar": "Migration", "category": f"{r['dataset']} | {r['population']}",
                      "unit": "percent" if r["measure"] == "percent_change" else "persons / permits (count)",
                      "source_indicator_code": str(int(r["indicator_id"])),
                      "definition": f"CAPMAS indicator {int(r['indicator_id'])}: dataset={r['dataset']}, flow={r['flow']}, breakdown={r['dimension']}. "
                                    "Name reconstructed from the fact rows (indicator not in the legacy catalogue)."}
    rows = []
    for r in m.to_dict("records"):
        y = int(r["year"])
        g = "NA"
        if r["dimension"] == "sex":
            g = {"Male": "M", "Female": "F", "Total": "T"}.get(r["category_en"], "NA")
        gov = "EG"
        if r["category_type"] == "governorate":
            gov = gov_lookup(r["category_en"], r["category_ar"]) or "EG"
        rows.append({"target_fact": "Fact_Migration", "indicator_code": f"CAPMAS_MIG_{int(r['indicator_id'])}", "frequency": "A",
                     "period_start": date(y, 1, 1), "period_end": date(y, 12, 31), "period_label": str(y), "value": r["value"],
                     "unit": "percent" if r["measure"] == "percent_change" else "count",
                     "country_iso3": r["iso3"] if r["category_type"] == "country" and isinstance(r["iso3"], str) else "NA",
                     "gender_code": g, "governorate_code": gov,
                     "category": f"{r['dimension']} | {r['category_type']} | {r['category_en']}"[:200],
                     "source_code": "LEGACY_CAPMAS_MIGRATION", "source_series_ref": f"row {int(r['row_id'])}",
                     "source_file": FILE + ":fact_migration",
                     "obs_status": ("suspect" if r["is_suspect"] == 1 else "ok") + ("; sparse_year" if r["is_sparse_year"] == 1 else ""),
                     "notes": (f"additive_component={r['is_additive_component']}; role={r['row_role']}; level={r['level']}; "
                               f"category_ar={r['category_ar']}; qa_verdict={r['qa_verdict']}; suggested_value={r['suggested_value']}")[:1000]})
    return pd.DataFrame(rows), inds


def _cbe_snapshot() -> tuple[pd.DataFrame, dict]:
    k = read("cbe_key_indicator")
    rows, inds = [], {}
    rate_map = {"Overnight Deposit Rate": "CBE_OVERNIGHT_DEPOSIT_RATE", "Overnight Lending Rate": "CBE_OVERNIGHT_LENDING_RATE",
                "Main Operation Rate": "CBE_MAIN_OPERATION_RATE", "Discount Rate": "CBE_DISCOUNT_RATE"}
    for r in k.to_dict("records"):
        ym = r["period_end_ym"]
        if not isinstance(ym, str):
            continue
        y, mo = int(ym[:4]), int(ym[5:7])
        base = {"frequency": "M", "period_start": date(y, mo, 1), "period_end": month_end(y, mo), "period_label": r["period_text"],
                "value": r["value_num"], "source_code": "LEGACY_CBE_SNAPSHOT", "source_file": FILE + ":cbe_key_indicator",
                "notes": f"{r['details']} | reported as '{r['reported_value_text']}' for '{r['period_text']}'"}
        if r["indicator_name"] in rate_map:
            code = rate_map[r["indicator_name"]]
            inds[code] = {"indicator_code": code, "indicator_name": f"CBE {r['indicator_name']} (rate in force)", "target_fact": "Fact_Interest_Rates",
                          "pillar": "Prices & Wages", "category": "CBE policy corridor", "unit": "percent per annum",
                          "source_indicator_code": r["indicator_name"], "definition": "CBE key-indicator snapshot carried over from the original project."}
            rows.append({**base, "target_fact": "Fact_Interest_Rates", "indicator_code": code, "unit": "percent per annum",
                         "currency_code": "EGP", "rate_type": "IN_FORCE", "obs_status": "snapshot"})
        elif r["indicator_name"].startswith("Headline Inflation"):
            code = "CBE_HEADLINE_INFLATION_URBAN_YOY"
            inds[code] = {"indicator_code": code, "indicator_name": "Annual headline urban CPI inflation (CAPMAS, as reported by CBE)",
                          "target_fact": "Fact_Inflation", "pillar": "Prices & Wages", "category": "CPI", "unit": "percent",
                          "source_indicator_code": r["indicator_name"], "definition": "Snapshot value carried over from the original project."}
            rows.append({**base, "target_fact": "Fact_Inflation", "indicator_code": code, "unit": "percent",
                         "urban_rural_code": "U", "expenditure_code": "CP00", "obs_status": "snapshot"})
        elif r["indicator_name"].startswith("Core Inflation"):
            code = "CBE_CORE_INFLATION_YOY"
            inds[code] = {"indicator_code": code, "indicator_name": "Annual core CPI inflation (CBE)", "target_fact": "Fact_Inflation",
                          "pillar": "Prices & Wages", "category": "CPI", "unit": "percent", "source_indicator_code": r["indicator_name"],
                          "definition": "Core CPI (excludes fruit & vegetables and regulated items), CBE. Snapshot carried over from the original project."}
            rows.append({**base, "target_fact": "Fact_Inflation", "indicator_code": code, "unit": "percent",
                         "urban_rural_code": "U", "expenditure_code": "CORE", "obs_status": "snapshot"})
    return pd.DataFrame(rows), inds


def parse(gov_lookup) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    frames, inds, issues = [], {}, []
    for fn in (_fx, _wfp, _fao, lambda: _migration(gov_lookup), _cbe_snapshot):
        df, ii = fn()
        frames.append(df); inds.update(ii)
    issues.append({"file": FILE, "issue": "cbe_key_indicator: NIR (USD 57.3bn) and remittances Jan-Aug 2026 not loaded to facts "
                                          "(cumulative non-standard period / no reserves fact); kept in staging.legacy_cbe_key_indicator"})
    stage = finalize(pd.concat(frames, ignore_index=True))
    idf = pd.DataFrame(inds.values())
    return stage, idf, issues
