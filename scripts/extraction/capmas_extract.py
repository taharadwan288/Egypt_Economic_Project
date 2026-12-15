"""Parse raw CAPMAS API downloads (data/raw/capmas/) into tidy staging CSVs.

Inputs (written by capmas_harvest.py, unchanged bytes):
  api/catalog/*.json                 - subject / governorate lookups
  api/indicators/pub<P>/ind_<I>_details.json  - api/Indicator/IndicatorDetails (metadata)
  api/indicators/pub<P>/ind_<I>_data.json     - api/Indicator/IndicatorFilter (values)
  api/population/*.json              - api/EgyptPopulation, api/GovernoratePopulation
  publications/pub15/*.xlsx          - Annual Bulletin of Employment, Wages & Working Hours

Outputs: data/processed/staging_capmas/capmas_<dataset>.csv  (+ _validation_report.json)
Values are kept exactly as published (no interpolation / zero filling).
"""
import calendar
import json
import re
import sys
from pathlib import Path

import pandas as pd

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "capmas"
OUT = ROOT / "data" / "processed" / "staging_capmas"

COLUMNS = ["indicator_code", "indicator_name", "value", "unit", "frequency", "period_start",
           "period_end", "period_label", "geography", "urban_rural", "sex", "age_group",
           "education_level", "economic_sector", "category", "currency", "source_file",
           "source_table", "notes"]
KEY = ["indicator_code", "period_start", "period_end", "geography", "urban_rural", "sex",
       "age_group", "education_level", "economic_sector", "category"]

# publication id -> output dataset
PUB_DATASET = {32: "cpi", 15: "wages", 11: "labour_force", 12: "labour_force",
               1: "public_sector_employees", 8: "hiecs_income_expenditure",
               108: "hiecs_income_expenditure", 200: "hiecs_income_expenditure",
               151: "population_census2017", 107: "population_census2017"}


def jload(p):
    return json.loads(Path(p).read_bytes().decode("utf-8"))


# ------------------------------------------------------------ helpers
AR_NORM = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": ""})


def norm_ar(s):
    s = (s or "").translate(AR_NORM)
    s = re.sub(r"[\s\-ً-ْ]", "", s)
    return s


# canonical English names keyed by CAPMAS api/Governorate id (API spelling kept where it is standard)
CANON_EN = {1: "Cairo", 2: "Port Said", 3: "Sharkia", 4: "Qalyubia", 5: "Giza", 6: "Alexandria",
            7: "Kafr El Sheikh", 8: "Gharbia", 9: "Menoufia", 10: "Beheira", 11: "Matrouh", 12: "Beni Suef",
            13: "Fayoum", 14: "Minya", 15: "Assiut", 16: "Sohag", 17: "Qena", 18: "Aswan", 19: "Luxor",
            20: "Red Sea", 21: "New Valley", 22: "Suez", 23: "Damietta", 24: "Dakahlia", 25: "Ismailia",
            26: "North Sinai", 27: "South Sinai"}
EN_ALIASES = {"sharqia": "Sharkia", "al sharqia": "Sharkia", "el sharkia": "Sharkia", "behera": "Beheira",
              "el beheira": "Beheira", "menia": "Minya", "menya": "Minya", "el minya": "Minya",
              "kafr el-sheikh": "Kafr El Sheikh", "kafr elsheikh": "Kafr El Sheikh", "kafr el shikh": "Kafr El Sheikh",
              "beni sueif": "Beni Suef", "bani suef": "Beni Suef", "bani swaif": "Beni Suef", "beni-suef": "Beni Suef",
              "port-said": "Port Said", "portsaid": "Port Said", "gharbeya": "Gharbia", "gharbiya": "Gharbia",
              "el gharbia": "Gharbia", "monufia": "Menoufia", "menofia": "Menoufia", "qaliubiya": "Qalyubia",
              "kalyoubia": "Qalyubia", "qalyoubia": "Qalyubia", "dakahliya": "Dakahlia", "daqahlia": "Dakahlia",
              "damietta": "Damietta", "ismailiya": "Ismailia", "faiyum": "Fayoum", "fayum": "Fayoum",
              "asyut": "Assiut", "assuit": "Assiut", "suhag": "Sohag", "sohaj": "Sohag", "matruh": "Matrouh",
              "marsa matrouh": "Matrouh", "alex": "Alexandria", "elsharqeya": "Sharkia", "behaira": "Beheira"}


def build_gov_lookup():
    gov = jload(RAW / "api/catalog/governorate.json")["data"]
    lk = {}
    for g in gov:
        en = CANON_EN.get(g["id"], g["governorateTranslations"][0]["name"].strip())
        lk[norm_ar(g["name"])] = en
        lk[norm_ar(g["name"]).removeprefix("ال")] = en
        lk[g["governorateTranslations"][0]["name"].strip().lower()] = en
        lk[en.lower()] = en
    for k, v in EN_ALIASES.items():
        lk.setdefault(k, v)
    # common alternative spellings seen in CAPMAS tables
    extra = {"الاسكندريه": "Alexandria", "اسكندريه": "Alexandria", "الاقصر": "Luxor", "اقصر": "Luxor",
             "6اكتوبر": "6th of October", "حلوان": "Helwan", "شمالسيناء": "North Sinai",
             "جنوبسيناء": "South Sinai", "البحرالاحمر": "Red Sea", "الوادىالجديد": "New Valley",
             "الواديالجديد": "New Valley", "مطروح": "Matrouh", "بورسعيد": "Port Said",
             "بنيسويف": "Beni Suef", "كفرالشيخ": "Kafr El Sheikh", "الشرقيه": "Sharkia",
             "القليوبيه": "Qalyubia", "الدقهليه": "Dakahlia", "المنوفيه": "Menoufia",
             "الغربيه": "Gharbia", "البحيره": "Beheira", "دمياط": "Damietta", "الاسماعيليه": "Ismailia",
             "السويس": "Suez", "الجيزه": "Giza", "الفيوم": "Fayoum", "المنيا": "Minya", "اسيوط": "Assiut",
             "سوهاج": "Sohag", "قنا": "Qena", "اسوان": "Aswan", "القاهره": "Cairo",
             "مدينهالاقصر": "Luxor", "الاسماعليه2": "Ismailia", "اسماعليه": "Ismailia", "الاسماعلية": "Ismailia",
             "بورسعيد2": "Port Said"}
    canon = {v.lower(): v for v in lk.values()}
    for k, v in extra.items():
        # use the API's own English spelling where it exists
        match = [c for c in canon.values() if c.lower().replace(" ", "") == v.lower().replace(" ", "")]
        lk.setdefault(norm_ar(k), match[0] if match else v)
    return lk


GOV = None


def match_gov(label_ar, label_en):
    if label_en and label_en.strip().lower() in GOV:
        return GOV[label_en.strip().lower()]
    n = norm_ar(label_ar)
    if n in GOV:
        return GOV[n]
    if n.removeprefix("ال") in GOV:
        return GOV[n.removeprefix("ال")]
    return None


TOTAL_RE = re.compile(r"^(total|grand total|the total|الإجمالي|الاجمالي|الإجمالى|الاجمالى|إجمالي|اجمالي|اجمالى|إجمالى|جملة|جمله|الجملة|الإجمالي العام|الاجمالى العام)$", re.I)


def is_total(ar, en):
    return bool(TOTAL_RE.match((en or "").strip()) or TOTAL_RE.match((ar or "").strip()))


def sex_of(ar, en):
    e = (en or "").lower()
    a = ar or ""
    if re.search(r"\bfemales?\b|\bwomen\b|\bfemale\b", e) or re.search(r"إناث|اناث|أنثى|انثى", a):
        return "Female"
    if re.search(r"\bmales?\b|\bmen\b", e) or re.search(r"ذكور|ذكر", a):
        return "Male"
    return ""


def ur_of(ar, en):
    e = (en or "").lower()
    a = ar or ""
    if "rural" in e or "ريف" in a:
        return "Rural"
    if "urban" in e or "حضر" in a:
        return "Urban"
    return ""


def dim_of_indicator(name_en):
    n = (name_en or "").lower()
    if re.search(r"gender|by sex|\bsex\b|male and female", n):
        return "sex"
    if re.search(r"age group|age categor", n):
        return "age_group"
    if re.search(r"education", n):
        return "education_level"
    if re.search(r"economic activit|type of sector|by sector|to sector|sector type|main sector|economic sector|different sectors", n):
        return "economic_sector"
    if re.search(r"geograph|governorate|region|republic areas|urban and rural|urban, rural", n):
        return "geography"
    return "category"


FREQ = {"monthly": "M", "quarterly": "Q", "annual": "A", "yearly": "A", "annually": "A"}


def period_fields(freq_name, year_type, year, month, quarter):
    f = (freq_name or "").strip().lower()
    code = FREQ.get(f)
    if code is None:
        if "month" in f:
            code = "M"
        elif "quarter" in f:
            code = "Q"
        elif "half" in f or "semi" in f:
            code = "H"
        else:
            code = "A"
    fiscal = (year_type == 2)
    notes = []
    if code == "M" and month:
        ys, m = year, int(month)
        if fiscal:  # CAPMAS shows fiscal year Y as (Y-1)/Y; months keep calendar numbering
            notes.append("source year type = fiscal; month treated as calendar month of year %s" % year)
        last = calendar.monthrange(ys, m)[1]
        return "M", "%04d-%02d-01" % (ys, m), "%04d-%02d-%02d" % (ys, m, last), "%04d-%02d" % (ys, m), notes
    if code == "Q" and quarter:
        q = int(quarter)
        if fiscal:
            # fiscal quarter q of FY (Y-1)/Y : Q1 = Jul-Sep of Y-1
            sm = ((q - 1) * 3 + 7)
            sy = year - 1 if sm <= 12 else year
            sm = sm if sm <= 12 else sm - 12
            em = sm + 2
            notes.append("fiscal-year quarter")
            return ("Q", "%04d-%02d-01" % (sy, sm), "%04d-%02d-%02d" % (sy, em, calendar.monthrange(sy, em)[1]),
                    "Q%d %d/%d" % (q, year - 1, year), notes)
        sm = (q - 1) * 3 + 1
        em = sm + 2
        return ("Q", "%04d-%02d-01" % (year, sm), "%04d-%02d-%02d" % (year, em, calendar.monthrange(year, em)[1]),
                "Q%d %d" % (q, year), notes)
    if code == "H" and quarter:
        h = 1 if int(quarter) == 2 else 2
        if fiscal:
            sy, sm = (year - 1, 7) if h == 1 else (year, 1)
            label = "H%d %d/%d" % (h, year - 1, year)
        else:
            sy, sm = year, (1 if h == 1 else 7)
            label = "H%d %d" % (h, year)
        em = sm + 5
        notes.append("half-year period (frequency code H not in standard list)")
        return "H", "%04d-%02d-01" % (sy, sm), "%04d-%02d-%02d" % (sy, em, calendar.monthrange(sy, em)[1]), label, notes
    # annual (or fallback when month/quarter missing)
    if fiscal:
        return "FY", "%04d-07-01" % (year - 1), "%04d-06-30" % year, "%d/%d" % (year - 1, year), notes
    if code != "A":
        notes.append("periodic=%s but no month/quarter given; treated as annual" % freq_name)
    return "A", "%04d-01-01" % year, "%04d-12-31" % year, "%d" % year, notes


def clean_html(s):
    return re.sub(r"<[^>]+>", " ", s or "").replace("\r", " ").replace("\n", " ").strip()


def currency_of(unit, name):
    t = ("%s %s" % (unit, name)).lower()
    if re.search(r"pound|egp|l\.e|جنيه|جنية", t) and not re.search(r"percent|%|rate|index|indices|ratio", (unit or "").lower()):
        return "EGP"
    return ""


# ------------------------------------------------------------ indicator API parser
def parse_indicators():
    rows_by_ds = {}
    meta_rows = []
    for det_path in sorted((RAW / "api/indicators").glob("pub*/ind_*_details.json")):
        pub = int(det_path.parent.name[3:])
        iid = int(det_path.name.split("_")[1])
        data_path = det_path.with_name("ind_%d_data.json" % iid)
        if not data_path.exists():
            continue
        det = jload(det_path).get("data") or {}
        dat = jload(data_path).get("data") or []
        tr = (det.get("indicatorTranslations") or [{}])[0]
        name_en = (tr.get("name") or "").strip()
        name_ar = (det.get("name") or "").strip()
        periodic = det.get("periodic") or {}
        per_en = ((periodic.get("periodicTranslations") or [{}])[0].get("name") or periodic.get("name") or "")
        mu = det.get("measureUnit") or {}
        unit = ((mu.get("measureUnitTranslations") or [{}])[0].get("name") or mu.get("name") or "").strip()
        year_type = det.get("yearTypeId")
        src_notes = clean_html(tr.get("notes") or det.get("notes"))
        main_src = (tr.get("mainSource") or det.get("mainSource") or "").strip()
        dim = dim_of_indicator(name_en)
        ds = PUB_DATASET.get(pub, "other")
        n_obs = 0
        for r in dat:
            lab_ar = (r.get("name") or "").strip()
            trs = r.get("filterTranslations") or []
            lab_en = (trs[0].get("name") if trs else "") or ""
            lab_en = lab_en.strip()
            # some 'English' translations are actually Arabic; keep both
            label = lab_en if lab_en and not re.search(r"[؀-ۿ]", lab_en) else ""
            dims = {"geography": "Egypt", "urban_rural": "", "sex": "", "age_group": "",
                    "education_level": "", "economic_sector": "", "category": label or lab_ar}
            gov = match_gov(lab_ar, lab_en)
            total = is_total(lab_ar, lab_en)
            if total and not label:
                dims["category"] = "Total"
            sx = sex_of(lab_ar, lab_en)
            ur = ur_of(lab_ar, lab_en)
            if gov:
                dims["geography"] = gov
            elif dim == "geography" and not total and not re.search(r"total egypt|^egypt$|الجمهورية|الجمهوريه", (lab_en + " " + lab_ar).lower()):
                dims["geography"] = ""  # sub-national region (not a governorate) -> see category
            if ur:
                dims["urban_rural"] = ur
            elif dim == "geography" and total:
                dims["urban_rural"] = "Total"
            if re.search(r"^total egypt$|إجمالى الجمهورية|اجمالى الجمهورية|اجمالي الجمهورية|إجمالي الجمهورية", lab_en + "|" + lab_ar, re.I) or lab_en.lower() == "total egypt":
                dims["urban_rural"] = "Total"
            if sx:
                dims["sex"] = sx
            elif dim == "sex" and total:
                dims["sex"] = "Total"
            if dim in ("age_group", "education_level", "economic_sector"):
                dims[dim] = "Total" if total else (label or lab_ar)
            for o in r.get("data") or []:
                v = o.get("value")
                if v is None or o.get("year") is None:
                    continue
                fcode, ps, pe, plabel, pnotes = period_fields(per_en, year_type, int(o["year"]), o.get("month"), o.get("quarter"))
                notes = ["label_ar=%s" % lab_ar]
                if name_ar:
                    notes.append("indicator_ar=%s" % name_ar)
                if main_src:
                    notes.append("source=%s" % main_src)
                if src_notes:
                    notes.append("source_note=%s" % src_notes)
                notes += pnotes
                rows_by_ds.setdefault(ds, []).append({
                    "indicator_code": "CAPMAS_IND_%d" % iid,
                    "indicator_name": name_en or name_ar,
                    "value": v,
                    "unit": unit,
                    "frequency": fcode,
                    "period_start": ps, "period_end": pe, "period_label": plabel,
                    **dims,
                    "currency": currency_of(unit, name_en),
                    "source_file": data_path.relative_to(RAW).as_posix(),
                    "source_table": "CAPMAS publication %d / indicator %d (api/Indicator/IndicatorFilter)" % (pub, iid),
                    "notes": "; ".join(notes),
                })
                n_obs += 1
        meta_rows.append({"publication_id": pub, "indicator_id": iid, "dataset": ds, "indicator_name_en": name_en,
                          "indicator_name_ar": name_ar, "periodic": per_en, "year_type_id": year_type,
                          "unit": unit, "n_series": len(dat), "n_obs": n_obs})
    return rows_by_ds, meta_rows


# ------------------------------------------------------------ population clock
def parse_population_clock():
    rows = []
    for p in sorted((RAW / "api/population").glob("egypt_*.json")):
        d = jload(p).get("data")
        if not d:
            continue
        day = d["date"][:10]
        rows.append(pop_row("CAPMAS_POPCLOCK_EGYPT", "Population clock estimate - Egypt", d["population"], day, "Egypt", p,
                            "api/EgyptPopulation?date=%s" % day))
    for p in sorted((RAW / "api/population").glob("gov_*_*-*.json")):
        d = jload(p).get("data")
        if not d:
            continue
        g = d["governorate"]
        en = CANON_EN.get(g["id"], g["governorateTranslations"][0]["name"])
        day = d["date"][:10]
        rows.append(pop_row("CAPMAS_POPCLOCK_GOV", "Population clock estimate - governorate", d["population"], day, en, p,
                            "api/GovernoratePopulation?date=%s&governorateId=%s" % (day, g["id"]),
                            extra="governorate_ar=%s; density_per_km2=%s" % (g["name"], d.get("populationDensity"))))
    return rows


def pop_row(code, name, value, day, geo, path, table, extra=""):
    return {"indicator_code": code, "indicator_name": name, "value": value, "unit": "persons", "frequency": "D",
            "period_start": day, "period_end": day, "period_label": day, "geography": geo, "urban_rural": "",
            "sex": "", "age_group": "", "education_level": "", "economic_sector": "", "category": "",
            "currency": "", "source_file": path.relative_to(RAW).as_posix(), "source_table": table,
            "notes": "CAPMAS population clock (point-in-time estimate served by the website widget)" + ("; " + extra if extra else "")}


# ------------------------------------------------------------ validation / writing
def validate_and_write(name, rows, report):
    df = pd.DataFrame(rows, columns=COLUMNS)
    for c in COLUMNS:
        if c != "value":
            df[c] = df[c].fillna("").astype(str)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    nulls = int(df["value"].isna().sum())
    dup_mask = df.duplicated(subset=KEY, keep=False)
    dups = int(dup_mask.sum())
    conflicting = 0
    if dups:
        g = df[dup_mask].groupby(KEY)["value"].nunique()
        conflicting = int((g > 1).sum())
    # exact duplicate rows (same key and same value) are dropped; conflicting ones are kept and flagged
    before = len(df)
    df = df.drop_duplicates(subset=KEY + ["value"], keep="first")
    if conflicting:
        m = df.duplicated(subset=KEY, keep=False)
        df.loc[m, "notes"] = df.loc[m, "notes"] + "; DUPLICATE_KEY_CONFLICT (source publishes >1 value for this key)"
    df = df.sort_values(["indicator_code", "period_start", "geography", "category"]).reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / ("capmas_%s.csv" % name)
    df.to_csv(path, index=False, encoding="utf-8")
    rep = {"file": path.name, "rows": len(df), "rows_before_exact_dedup": before,
           "indicators": int(df["indicator_code"].nunique()),
           "period_start_min": df["period_start"].min() if len(df) else None,
           "period_end_max": df["period_end"].max() if len(df) else None,
           "null_values": nulls, "duplicate_key_rows_raw": dups, "conflicting_duplicate_keys": conflicting,
           "frequencies": df["frequency"].value_counts().to_dict(),
           "empty_required": {c: int((df[c] == "").sum()) for c in ["indicator_code", "unit", "frequency", "period_start", "period_end"]}}
    report[name] = rep
    print(name, json.dumps(rep, ensure_ascii=False))
    return df


def main():
    global GOV
    GOV = build_gov_lookup()
    report = {}
    rows_by_ds, meta = parse_indicators()
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(meta).to_csv(OUT / "_capmas_indicator_catalog.csv", index=False, encoding="utf-8")
    import capmas_wages_excel  # local module in scripts/extraction
    wx = capmas_wages_excel.parse_all(RAW, gov_lookup=match_gov)
    if wx:
        rows_by_ds["wages_bulletin_governorate"] = wx
    pop = parse_population_clock()
    if pop:
        rows_by_ds["population_clock"] = pop
    import capmas_pop_pdf
    prow, plog = capmas_pop_pdf.parse_all(RAW, norm_ar, GOV)
    report["_population_estimates_pdf_log"] = [list(x) for x in plog]
    if prow:
        rows_by_ds["population_estimates_governorate"] = prow
    for ds, rows in sorted(rows_by_ds.items()):
        validate_and_write(ds, rows, report)
    (OUT / "_validation_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
