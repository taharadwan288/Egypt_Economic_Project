"""Parse the governorate ('geographical distribution') tables of the CAPMAS
Annual Bulletin of Employment, Wages & Working Hours (publication 15) Excel files.

Raw files: data/raw/capmas/publications/pub15/pub15_<year>_0.xlsx
Each year's workbook has a different layout, so tables are located by their
Arabic title (must mention geographical distribution + wages, and not
education / occupations) and columns are labelled from the header rows.
Values are kept exactly as stored in the workbook.
"""
import re
from pathlib import Path

import sys
import openpyxl

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

AR_NORM = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": "", "َ": "", "ّ": ""})


def n(s):
    return re.sub(r"\s+", " ", (str(s) if s is not None else "").translate(AR_NORM)).strip()


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def has_ar(s):
    return bool(re.search(r"[؀-ۿ]", str(s or "")))


SEX = {"ذكور": "Male", "اناث": "Female", "جمله": "Total", "جمله العاملين": "Total", "الاجمالي": "Total", "جمله العاملين -": "Total"}
SECTOR = {"عام": "Public/Public business sector", "خاص": "Private sector", "جمله": "Total"}
GROUP = {"العمال": "Production workers", "العمال بالغين واحداث": "Production workers (adults & juveniles)",
         "اداريين وفنيين وكتبه": "Administrative, technical & clerical staff",
         "جمله العــــــــاملين": "All employees", "جمله العاملين": "All employees",
         "دائم": "Permanent", "مؤقت": "Temporary", "موسمي": "Seasonal", "الاجمالي": "All stability types"}


def classify_header(text):
    t = n(text)
    t2 = re.sub(r"[ـ]+", "", t)
    if t2 in ("ذكور",):
        return ("sex", "Male")
    if t2 in ("اناث",):
        return ("sex", "Female")
    if t2.startswith("جمله") and ("العاملين" not in t2 or t2.startswith("جمله العاملين")):
        # 'جمله' under sex headers / 'جمله العاملين' as group
        return ("sexgroup", "Total")
    if t2 in ("الاجمالي",):
        return ("sexgroup", "Total")
    if t2.startswith("العمال"):
        return ("group", GROUP.get(t2, "Production workers"))
    if t2.startswith("اداريين"):
        return ("group", "Administrative, technical & clerical staff")
    if t2 in ("دائم", "مؤقت", "موسمي"):
        return ("group", GROUP[t2])
    return None


def metric_of(text):
    t = n(text)
    if "منشا" in t:
        return "estab"
    if "اجر" in t:
        return "wage"
    if "ساعات" in t:
        return "hours"
    if t == "عدد":
        return "count"
    return None


def find_tables(wb):
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        title = ""
        for r in rows[:4]:
            for v in r:
                if isinstance(v, str) and has_ar(v) and len(v) > 40:
                    title = v
                    break
            if title:
                break
        tn = n(title)
        if "توزيع الجغراف" in tn and ("اجور" in tn) and "التعليميه" not in tn and "المهن" not in tn:
            yield ws.title, title, rows


def parse_table(year, sheet, title, rows, fname):
    tn = n(title)
    weekly = "الاسبوعيه" in tn
    monthly = "الشهريه" in tn
    # sector given by title (2020+) when rows do not carry عام/خاص
    if "والقطاع الخاص" in tn:
        title_sector = "Total"
    elif "بالقطاع الخاص" in tn or "لمنشات القطاع الخاص" in tn:
        title_sector = "Private sector"
    elif "العام" in tn:
        title_sector = "Public/Public business sector"
    else:
        title_sector = ""
    if tn.startswith("عدد العمال"):
        base_group = "Production workers"
    elif tn.startswith("عدد الاداريين"):
        base_group = "Administrative, technical & clerical staff"
    elif "الدائمين" in tn:
        base_group = "Permanent employees"
    else:
        base_group = "All employees"
    # metric row: contains 'عدد' and a wage cell
    mrow = None
    for i, r in enumerate(rows[:15]):
        cells = [n(v) for v in r]
        if "عدد" in cells and any("اجر" in c for c in cells):
            mrow = i
            break
    if mrow is None:
        return [], "no metric row"
    hstart = None
    for i in range(mrow, -1, -1):
        if any(n(v) == "المحافظه" for v in rows[i]):
            hstart = i
            break
    if hstart is None:
        hstart = max(0, mrow - 3)
    width = max(len(r) for r in rows)
    colinfo = {c: {"sex": None, "group": None, "metric": None} for c in range(width)}
    for i in range(hstart, mrow + 1):
        r = rows[i] + [None] * (width - len(rows[i]))
        if not any(has_ar(v) for v in r):
            continue  # English-only header rows are not used for labels
        cur = None
        for c in range(width):
            v = r[c]
            if v is not None and str(v).strip() != "":
                cur = v if has_ar(v) else None
                if i == mrow:
                    colinfo[c]["metric"] = metric_of(v) if has_ar(v) else None
                    continue
                if has_ar(v) and metric_of(v) == "estab":
                    colinfo[c]["metric"] = "estab"
                    cur = None
                    continue
            if i == mrow or cur is None:
                continue
            cl = classify_header(cur)
            if cl:
                k, val = cl
                if k == "sex":
                    colinfo[c]["sex"] = val
                elif k == "sexgroup":
                    # 'جمله' : sex total if a sex header exists in the same row, else group total
                    rowtexts = [n(x) for x in r if x is not None]
                    if "ذكور" in rowtexts:
                        colinfo[c]["sex"] = "Total"
                    else:
                        colinfo[c]["group"] = "All employees" if "العاملين" in n(cur) else "All stability types"
                elif k == "group":
                    colinfo[c]["group"] = val
    out = []
    gov = None
    data_texts = {n(v) for r in rows[mrow + 1:] for v in r if isinstance(v, str)}
    row_sector_tbl = "عام" in data_texts or "خاص" in data_texts
    row_sex_tbl = "ذكور" in data_texts
    for i in range(mrow + 1, len(rows)):
        r = rows[i] + [None] * (width - len(rows[i]))
        nums = [c for c in range(width) if is_num(r[c]) and colinfo[c]["metric"]]
        texts = [(c, r[c]) for c in range(width) if isinstance(r[c], str) and has_ar(r[c])]
        if not nums:
            continue
        rowsex = None
        sec = None
        for k, (c, t) in enumerate(texts):
            tt = n(t)
            if tt in ("عام", "خاص"):
                sec = SECTOR[tt]
            elif tt in ("ذكور", "اناث"):
                rowsex = {"ذكور": "Male", "اناث": "Female"}[tt]
            elif tt == "جمله" and (row_sector_tbl or row_sex_tbl):
                if row_sector_tbl:
                    sec = "Total"
                else:
                    rowsex = "Total"
            elif k == 0:
                gov = t.strip()
        for c in nums:
            ci = colinfo[c]
            metric = ci["metric"]
            sex = ci["sex"] or rowsex or ""
            group = ci["group"] or base_group
            sector = sec or title_sector
            out.append({"year": year, "governorate_ar": gov, "sector": sector, "sex": sex, "group": group,
                        "metric": metric, "value": r[c], "weekly": weekly, "monthly": monthly,
                        "sheet": sheet, "title": title, "file": fname, "row": i + 1, "col": c + 1})
    return out, "ok"


def to_rows(recs, gov_lookup, raw_root):
    rows = []
    for x in recs:
        g = x["governorate_ar"] or ""
        gn = n(g)
        if "الاجمالي العام" in gn or gn == "الاجمالي":
            geo = "Egypt"
        else:
            geo = gov_lookup(g, "") or ""
        per = "week" if x["weekly"] else ("month" if x["monthly"] else "")
        m = x["metric"]
        if m == "wage":
            code = "CAPMAS_WB_AVG_WAGE_%s" % ("WEEKLY" if per == "week" else "MONTHLY")
            name = "Average %s cash wage (Employment, Wages & Working Hours bulletin)" % ("weekly" if per == "week" else "monthly")
            unit = "EGP per %s" % per
            cur = "EGP"
        elif m == "hours":
            code = "CAPMAS_WB_AVG_HOURS_%s" % ("WEEKLY" if per == "week" else "MONTHLY")
            name = "Average working hours per %s (Employment, Wages & Working Hours bulletin)" % per
            unit = "hours per %s" % per
            cur = ""
        elif m == "count":
            code, name, unit, cur = "CAPMAS_WB_EMPLOYEES", "Number of employees (Employment, Wages & Working Hours bulletin)", "persons", ""
        else:
            code, name, unit, cur = "CAPMAS_WB_ESTABLISHMENTS", "Number of establishments (Employment, Wages & Working Hours bulletin)", "establishments", ""
        ref = "first week of July" if "يوليو" in x["title"] else ("June" if re.search(r"يوني", x["title"]) else "")
        y = x["year"]
        notes = ["reference period: %s %d" % (ref, y), "governorate_ar=%s" % g, "title_ar=%s" % re.sub(r"\s+", " ", x["title"]).strip(),
                 "cell=R%dC%d" % (x["row"], x["col"])]
        if y >= 2020:
            notes.append("from 2020 the bulletin reports weighted totals (much larger employee counts than 2010-2019); treat as series break")
        if geo == "":
            notes.append("row label not matched to a governorate")
        rows.append({
            "indicator_code": code, "indicator_name": name, "value": x["value"], "unit": unit, "frequency": "A",
            "period_start": "%d-01-01" % y, "period_end": "%d-12-31" % y, "period_label": "%s %d" % (ref, y) if ref else str(y),
            "geography": geo, "urban_rural": "", "sex": x["sex"], "age_group": "", "education_level": "",
            "economic_sector": x["sector"], "category": x["group"], "currency": cur,
            "source_file": "publications/pub15/%s" % x["file"], "source_table": x["sheet"].strip(),
            "notes": "; ".join(notes)})
    return rows


def parse_all(raw_root, gov_lookup=None):
    if gov_lookup is None:
        import capmas_extract
        gov_lookup = capmas_extract.match_gov
    recs = []
    for f in sorted((Path(raw_root) / "publications/pub15").glob("pub15_*_0.xlsx")):
        year = int(f.name.split("_")[1])
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        for sheet, title, rows in find_tables(wb):
            out, status = parse_table(year, sheet, title, rows, f.name)
            print("wages-excel", f.name, sheet.strip(), status, len(out))
            recs.extend(out)
    return to_rows(recs, gov_lookup, raw_root)
