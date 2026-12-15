"""Extract governorate population totals (males / females / total) from the CAPMAS
'Population Estimates' publication (id 150) PDFs.

The PDFs hold estimated population by qism/shiakha for each governorate; each
governorate block ends with a line 'جملة <governorate>' / 'إجمالى <governorate>'.
pdfplumber returns Arabic in visual (reversed) order, so the text part of a line is
reversed to logical order. A line is accepted only when (a) it names a governorate
immediately after the total word and (b) males + females == total exactly.
Governorates whose total line cannot be found/validated are simply absent (no imputation).
"""
import re
from pathlib import Path

import pdfplumber

LINE_RE = re.compile(r"^\s*(\d[\d,]*)\s+(\d[\d,]*)\s+(\d[\d,]*)\s+(.+?)\s*$")
DATE_RE = re.compile(r"(\d{4})\s*/\s*(\d{1,2})\s*/\s*(\d{1,2})")


def parse_file(path, norm_ar, gov_keys):
    """gov_keys: dict normalized-arabic -> English name."""
    # The lam-alef ligature survives un-reversed in pdfplumber's visual text, so after
    # reversing, 'لا' and 'ال' can be swapped. Matching is therefore done on a skeleton
    # with all alef and lam letters removed.
    def skel(s):
        return re.sub(r"[الء]", "", s)
    sk = {}
    for k, v in gov_keys.items():
        s = skel(k)
        if len(s) >= 2 and not s.isdigit():
            sk.setdefault(s, v)
    keys = sorted(sk, key=len, reverse=True)
    pat = re.compile(r"(?:جمه|جمي)(" + "|".join(re.escape(k) for k in keys) + r")")
    gov_keys = sk

    def gov_exact(visual_name):
        logical = re.sub(r"\(cid:\d+\)", "", visual_name)[::-1]
        s = skel(norm_ar(logical))
        s = re.sub(r"[^؀-ۿ0-9]", "", s)
        return gov_keys.get(s), logical.strip()

    a_out, b_out, c_out = [], [], []
    ref_date = None
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages):
            text = re.sub(r"\(cid:\d+\)", "", page.extract_text() or "")
            if ref_date is None:
                m = DATE_RE.search(text)
                if m:
                    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    if 1 <= mo <= 12 and 1 <= d <= 31:
                        ref_date = "%04d-%02d-%02d" % (y, mo, d)
            # method C: summary table lines: 9 integers (total T/F/M, rural T/F/M, urban T/F/M) + governorate
            for line in text.split("\n"):
                mc = re.match(r"^\s*((?:\d+\s+){9})(\S.*?)\s*$", line)
                if mc:
                    nums = [int(x) for x in mc.group(1).split()]
                    gname, lab = gov_exact(mc.group(2))
                    tt, tf, tm, rt, rf, rm, ut, uf, um = nums
                    if gname and tf + tm == tt and rf + rm == rt and uf + um == ut and ut + rt == tt:
                        c_out.append({"gov": gname, "label_ar": lab, "total": tt, "male": tm, "female": tf,
                                      "urban": ut, "rural": rt, "page": pno + 1, "method": "summary table"})
                    continue
                # method A: 'جملة <gov>' lines: total females males label
                m = LINE_RE.match(line)
                if not m:
                    continue
                total, fem, mal = (int(g.replace(",", "")) for g in m.group(1, 2, 3))
                logical = m.group(4)[::-1]
                g = pat.search(skel(norm_ar(logical)))
                if g and mal + fem == total:
                    a_out.append({"gov": gov_keys[g.group(1)], "label_ar": logical.strip(), "total": total,
                                  "male": mal, "female": fem, "page": pno + 1, "method": "governorate total line"})
            # method B: per-governorate page with 'إجمالى المحافظة' block followed by males / females / total
            flat = text.replace("\n", " / ")
            hb = re.search(r"/\s*([^/:]+?)\s*:\s*ةـ*ظفاحم", flat)
            mb = re.search(r"ةظفاحملا\s*[ىي]لامج[إا](.{0,200})", flat)
            if hb and mb:
                mm = re.search(r"(\d+)\s*روكذ.{0,40}?(\d+)\s*ثانإ.{0,40}?(\d+)\s*ةلمج", mb.group(1))
                gname, lab = gov_exact(hb.group(1))
                if mm and gname:
                    mal, fem, tot = (int(x) for x in mm.groups())
                    if mal + fem == tot:
                        b_out.append({"gov": gname, "label_ar": "اجمالى المحافظة - " + lab, "total": tot,
                                      "male": mal, "female": fem, "page": pno + 1, "method": "governorate page total"})
    res = {}
    for r in c_out + b_out:  # priority: summary table, then governorate page
        res.setdefault(r["gov"], r)
    best_a = {}
    for r in a_out:  # sub-area lines may also carry the governorate name: keep the largest
        if r["gov"] not in best_a or r["total"] > best_a[r["gov"]]["total"]:
            best_a[r["gov"]] = r
    for g, r in best_a.items():
        res.setdefault(g, r)
    return ref_date, list(res.values())


def parse_all(raw_root, norm_ar, gov_lookup_dict):
    rows = []
    log = []
    for f in sorted((Path(raw_root) / "publications/pub150").glob("pub150_*.pdf")):
        try:
            ref_date, recs = parse_file(f, norm_ar, gov_lookup_dict)
        except Exception as e:  # unreadable PDF
            log.append((f.name, "error %s" % e))
            continue
        log.append((f.name, ref_date, len(recs)))
        if not ref_date:
            continue
        for r in recs:
            combos = [("Total", "", "total"), ("Male", "", "male"), ("Female", "", "female")]
            if "urban" in r:
                combos += [("Total", "Urban", "urban"), ("Total", "Rural", "rural")]
            for sex, ur, key in combos:
                rows.append({
                    "indicator_code": "CAPMAS_POP_EST_GOV", "indicator_name": "Estimated population by governorate (Population Estimates bulletin)",
                    "value": r[key], "unit": "persons", "frequency": "D", "period_start": ref_date, "period_end": ref_date,
                    "period_label": ref_date, "geography": r["gov"], "urban_rural": ur, "sex": sex, "age_group": "",
                    "education_level": "", "economic_sector": "", "category": "", "currency": "",
                    "source_file": "publications/pub150/%s" % f.name, "source_table": "PDF page %d" % r["page"],
                    "notes": "point-in-time estimate; label_ar=%s; method=%s; parsed from PDF text, males+females==total verified" % (r["label_ar"], r["method"])})
    return rows, log
