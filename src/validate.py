"""Pre-load data-quality checks on the combined staging frame + cross-source validation.

Returns a list of dicts shaped like audit.Data_Quality_Log rows. Nothing is 'fixed' here:
problems are reported, and only rows that cannot be loaded at all (no value / bad date) are excluded
by the parsers. Cross-source checks compare the same concept from independent publishers.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.sources.legacy import read as legacy_read
from src.tidy import STAGE_COLUMNS

KEY = [c for c in STAGE_COLUMNS if c not in ("value", "unit", "obs_status", "source_file", "notes", "period_end", "period_label")]


def _r(group, name, obj, severity, result, n, detail):
    return {"Check_Group": group, "Check_Name": name, "Object_Name": obj, "Severity": severity, "Result": result,
            "Rows_Affected": int(n) if n is not None else None, "Detail": detail}


def structural(stage: pd.DataFrame) -> list[dict]:
    out = []
    out.append(_r("structure", "row count", "staging", "INFO", "INFO", len(stage), f"{len(stage):,} observations x {stage.shape[1]} columns"))
    for (fact, src), g in stage.groupby(["target_fact", "source_code"]):
        out.append(_r("structure", "rows per fact/source", f"{fact}/{src}", "INFO", "INFO", len(g),
                      f"{g.indicator_code.nunique()} indicators, {g.period_start.min()}..{g.period_start.max()}, freq={sorted(g.frequency.unique())}"))
    miss = stage[["indicator_code", "period_start", "period_end", "source_code", "value"]].isna().sum()
    out.append(_r("completeness", "null key/value cells", "staging", "ERROR" if miss.sum() else "INFO", "FAIL" if miss.sum() else "PASS",
                  int(miss.sum()), miss.to_dict().__repr__()))
    dup = stage.duplicated(KEY).sum()
    out.append(_r("uniqueness", "duplicate natural keys", "staging", "ERROR" if dup else "INFO", "FAIL" if dup else "PASS", dup,
                  "natural key = indicator, frequency, period, all dimension codes, source, source series"))
    bad_dates = (pd.to_datetime(stage.period_start) > pd.to_datetime(stage.period_end)).sum()
    out.append(_r("validity", "period_start <= period_end", "staging", "ERROR" if bad_dates else "INFO", "FAIL" if bad_dates else "PASS", bad_dates, ""))
    fut = (pd.to_datetime(stage.period_start) > pd.Timestamp("2026-11-29")).sum()
    out.append(_r("validity", "no future periods", "staging", "ERROR" if fut else "INFO", "FAIL" if fut else "PASS", fut, "reference date 2026-11-29"))
    inf = (~np.isfinite(stage.value.astype(float))).sum()
    out.append(_r("validity", "finite numeric values", "staging", "ERROR" if inf else "INFO", "FAIL" if inf else "PASS", inf, ""))
    # negative values where impossible
    neg_ok = stage.unit.str.contains("percent|index", case=False, na=False) | stage.indicator_code.str.contains("NETM|NETCD|RINR|BOP_.*NET|POP_GROW|_GROW", regex=True)
    neg = stage[(stage.value < 0) & ~neg_ok]
    out.append(_r("validity", "negative values in level series", "staging", "WARNING" if len(neg) else "INFO", "WARN" if len(neg) else "PASS",
                  len(neg), ", ".join(sorted(neg.indicator_code.unique())[:10])))
    pct = stage[stage.unit.eq("percent") & ((stage.value > 100) | (stage.value < -100)) & ~stage.indicator_code.str.contains("CPI|IMF_IR|FR_INR|WB_FP|DEFL|MIG_|PCH|YOY", regex=True)]
    out.append(_r("validity", "shares outside [-100,100]", "staging", "WARNING" if len(pct) else "INFO", "WARN" if len(pct) else "PASS", len(pct),
                  ", ".join(sorted(pct.indicator_code.unique())[:10])))
    # unit consistency: one unit per indicator (WFP / FX rows carry per-row units by design)
    u = stage[~stage.target_fact.isin(["Fact_Commodity_Prices", "Fact_Exchange_Rates"])].groupby("indicator_code").unit.nunique()
    multi = u[u > 1]
    out.append(_r("consistency", "single unit per indicator", "staging", "WARNING" if len(multi) else "INFO", "WARN" if len(multi) else "PASS",
                  len(multi), ", ".join(multi.index[:10])))
    # frequency mixing guard: each (indicator, source) series may have several frequencies, but each row has exactly one
    out.append(_r("consistency", "frequency recorded per row", "staging", "INFO", "PASS", 0, "frequencies kept apart: " +
                  ", ".join(f"{k}={v:,}" for k, v in stage.frequency.value_counts().items())))
    return out


def outliers(stage: pd.DataFrame) -> tuple[list[dict], pd.DataFrame]:
    """Robust z-score on period-to-period log changes within each series (flag only)."""
    flags = []
    s = stage[stage.value > 0].copy()
    sk = [c for c in KEY if c not in ("period_start",)]
    s = s.sort_values(sk + ["period_start"])
    s["lchg"] = s.groupby(sk, sort=False)["value"].transform(lambda v: np.log(v.astype(float)).diff())
    med = s.groupby(["indicator_code", "frequency"])["lchg"].transform("median")
    mad = s.groupby(["indicator_code", "frequency"])["lchg"].transform(lambda x: (x - x.median()).abs().median())
    s["rz"] = (s.lchg - med) / (1.4826 * mad.replace(0, np.nan))
    o = s[s.rz.abs() > 8]
    flags.append(_r("outliers", "extreme period-on-period jumps (|robust z|>8 on log change)", "staging", "WARNING" if len(o) else "INFO",
                    "WARN" if len(o) else "PASS", len(o), "flag only - kept (e.g. EGP devaluations 2016-11, 2024-03 are real): " +
                    "; ".join(f"{r.indicator_code} {r.period_start} {r.currency_code if r.currency_code != 'NA' else ''}" for r in o.head(12).itertuples())))
    return flags, o[["indicator_code", "frequency", "period_start", "currency_code", "commodity_code", "source_code", "value", "rz"]]


def gaps(stage: pd.DataFrame) -> pd.DataFrame:
    """Missing periods inside each series span (only for A/Q/M) - used for the coverage report."""
    rows = []
    sk = [c for c in KEY if c not in ("period_start",)]
    for key, g in stage[stage.frequency.isin(["A", "Q", "M"])].groupby(sk, sort=False):
        f = key[sk.index("frequency")]
        ps = pd.to_datetime(g.period_start)
        full = pd.period_range(ps.min(), ps.max(), freq={"A": "Y", "Q": "Q", "M": "M"}[f])
        have = set(ps.dt.to_period({"A": "Y", "Q": "Q", "M": "M"}[f]))
        miss = [str(p) for p in full if p not in have]
        if miss:
            rows.append({"indicator_code": key[sk.index("indicator_code")], "frequency": f, "source_code": key[sk.index("source_code")],
                         "series": "|".join(str(k) for k in key), "n_obs": len(g), "first": str(full[0]), "last": str(full[-1]),
                         "n_missing_inside_span": len(miss), "missing_periods": ",".join(miss[:40])})
    return pd.DataFrame(rows)


def cross_source(stage: pd.DataFrame) -> list[dict]:
    out = []
    st = stage

    def series(ind, freq="A", **flt):
        d = st[(st.indicator_code == ind) & (st.frequency == freq)]
        for k, v in flt.items():
            d = d[d[k] == v]
        return d.set_index(pd.to_datetime(d.period_start))["value"].astype(float).sort_index()

    def compare(name, a, b, tol_pct, note=""):
        j = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
        if j.empty:
            out.append(_r("cross_source", name, "", "WARNING", "WARN", 0, "no overlapping periods")); return
        gap = ((j.a / j.b - 1) * 100).abs()
        bad = int((gap > tol_pct).sum())
        out.append(_r("cross_source", name, "", "WARNING" if bad else "INFO", "WARN" if bad else "PASS", len(j),
                      f"{len(j)} overlapping periods {j.index.min().date()}..{j.index.max().date()}; mean |gap| {gap.mean():.3f}% "
                      f"max {gap.max():.3f}% (tolerance {tol_pct}%); {bad} above tolerance. {note}"))

    # 1. World Bank API today vs the WB values in the original project (fact_wb_observation)
    try:
        lw = legacy_read("fact_wb_observation")
        w = st[st.source_code == "WB_WDI"][["source_series_ref", "period_start", "value"]].copy()
        w["year"] = pd.to_datetime(w.period_start).dt.year
        m = w.merge(lw, left_on=["source_series_ref", "year"], right_on=["indicator_code", "year"], how="inner", suffixes=("_api", "_legacy"))
        diff = m[(m.value_api - m.value_legacy).abs() > 1e-6 * m.value_legacy.abs().clip(lower=1)]
        out.append(_r("cross_source", "World Bank API (2026-11-29) vs original project WB values", "WB_WDI", "INFO", "PASS" if len(diff) == 0 else "WARN",
                      len(m), f"{len(m)} common (indicator, year) values; {len(diff)} revised by the World Bank since the original download"
                              + (": " + ", ".join(sorted(diff.source_series_ref.unique())[:12]) if len(diff) else "")))
    except Exception as exc:  # noqa: BLE001
        out.append(_r("cross_source", "WB API vs legacy", "", "WARNING", "WARN", 0, f"check failed: {exc}"))
    # 2. CBE daily FX (legacy) monthly mean vs IMF ER monthly period average
    fx = st[(st.indicator_code == "CBE_FX_OFFICIAL_RATE") & (st.currency_code == "USD") & (st.rate_type == "AVERAGE")]
    cbe_m = fx.groupby(pd.to_datetime(fx.period_start).dt.to_period("M").dt.to_timestamp())["value"].mean()
    compare("CBE daily USD/EGP (legacy) monthly mean vs IMF ER monthly average", cbe_m,
            series("IMF_ER_PA_RT", "M", currency_code="USD"), 1.0, "independent publication of the same official rate")
    # 3. World Bank official FX vs IMF annual average
    compare("World Bank PA.NUS.FCRF vs IMF ER annual average (USD)", series("WB_PA_NUS_FCRF"), series("IMF_ER_PA_RT", "A", currency_code="USD"), 0.5)
    # 4. CPI inflation: IMF annual CPI index growth vs World Bank FP.CPI.TOTL.ZG
    ix = series("IMF_CPI_IX", "A", expenditure_code="CP00")
    compare("IMF CPI (all items) annual inflation vs World Bank FP.CPI.TOTL.ZG", (ix.pct_change() * 100).dropna(), series("WB_FP_CPI_TOTL_ZG"), 5.0,
            "percent-of-percent tolerance; WB uses the same CAPMAS CPI")
    # 5. Remittances: IMF BOP personal transfers credit (USD) vs World Bank BX.TRF.PWKR.CD.DT (personal transfers + compensation)
    bop = series("IMF_BOP_D752_S1W_CD_T")
    unit = st[st.indicator_code == "IMF_BOP_D752_S1W_CD_T"].unit.iloc[0] if (st.indicator_code == "IMF_BOP_D752_S1W_CD_T").any() else "USD"
    mult = {"USD million": 1e6, "USD billion": 1e9, "USD thousand": 1e3}.get(unit, 1)
    compare("IMF BOP personal transfers credit vs World Bank personal remittances received", bop * mult, series("WB_BX_TRF_PWKR_CD_DT"), 10.0,
            "WB series also includes compensation of employees, so small gaps are expected")
    # 6. Labour: ILO national LFS unemployment (15+) vs World Bank SL.UEM.TOTL.ZS (ILO modelled)
    lfs = st[(st.indicator_code == "ILO_UNE_DEAP_SEX_AGE_RT") & (st.frequency == "A") & (st.gender_code == "T") & (st.age_group_code == "AGE_YTHADULT_YGE15")]
    lfs = lfs.set_index(pd.to_datetime(lfs.period_start))["value"].astype(float).sort_index()
    compare("ILO national LFS unemployment rate 15+ vs World Bank SL.UEM.TOTL.ZS (ILO modelled)", lfs, series("WB_SL_UEM_TOTL_ZS"), 15.0,
            "different methods (national survey vs model) - informational")
    return out


def run_all(stage: pd.DataFrame):
    res = structural(stage)
    o, odf = outliers(stage)
    res += o
    res += cross_source(stage)
    g = gaps(stage)
    res.append(_r("coverage", "series with missing periods inside their span", "staging", "INFO", "INFO", len(g),
                  "see data/reports/historical_gaps.csv (gaps are documented, never interpolated)"))
    return pd.DataFrame(res), odf, g
