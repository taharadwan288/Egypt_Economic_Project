"""Harvest raw data from CAPMAS's public website API.

The CAPMAS homepage (https://www.capmas.gov.eg) is a React SPA. Its bundle
(/static/js/main.9871c897.js) defines API_ENDPOINT_URL = https://www.capmas.gov.eg:8080
and the relative endpoints used below (api/Subject, api/Subject/SubSubjectWithIndicator/{id},
api/Indicator/IndicatorDetails, api/Indicator/IndicatorFilter, api/Governorate,
api/GovernoratePopulation, api/GovernoratePopulation/MinAndMaxDate, api/EgyptPopulation,
api/Publication/{id}, api/Publication/PublicationPeriods, api/Publication/SearchPublicationDetail,
api/MediaUploader/download). Only these public, unauthenticated endpoints are used.

Raw responses are saved byte-for-byte under data/raw/capmas/ and logged in _manifest.json.
Re-running skips files that already exist (resumable).

Usage:  python -I capmas_harvest.py [stage ...]
stages: catalog indicators population publications   (default: all)
"""
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "capmas"
MANIFEST = RAW / "_manifest.json"
LOG = ROOT / "logs" / "capmas_harvest.log"

SITE = "https://www.capmas.gov.eg"
API = "https://www.capmas.gov.eg:8080"
UA = "Mozilla/5.0 (compatible; EgyptEconomicResearch/1.0)"
HEADERS = {"User-Agent": UA, "Accept": "application/json, text/plain, */*",
           "locale": "en", "Origin": SITE}
DELAY = 1.25

# sub-subject id -> main subject id (from api/Subject)
SUBSUBJECTS = {13: 1, 25: 2, 22: 2, 20: 2}
# publications whose indicators are harvested via the indicator API
INDICATOR_PUBS = {32: 13, 15: 25, 11: 25, 12: 25, 1: 25, 8: 22, 151: 20, 107: 20, 108: 22, 200: 22}
# publications whose Excel/PDF files are downloaded: id -> (min_year, want_pdf_if_no_excel, latest_only)
FILE_PUBS = {15: (2010, True, False),   # Annual Bulletin of Employment, Wages & Working Hours
             12: (2010, True, False),   # LFS annual
             11: (2010, False, True),   # LFS quarterly (latest only)
             32: (2010, False, True),   # CPI monthly bulletin (latest only)
             8: (2010, True, False),    # HIECS
             112: (2010, True, False),  # Characteristics of poor families
             150: (2010, True, False),  # Population estimates
             154: (2017, True, False)}  # Census 2017 population & housing conditions

session = requests.Session()
session.headers.update(HEADERS)
_last = [0.0]
BLOCKED = []


def log(msg):
    line = "%s %s" % (dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), msg)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line.encode("ascii", "replace").decode(), flush=True)


def load_manifest():
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return []


manifest = load_manifest()
_known = {m["file"] for m in manifest}


def save_manifest():
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


class Blocked(Exception):
    pass


def get(url, params=None, timeout=120, tries=3):
    for attempt in range(tries):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = session.get(url, params=params, timeout=timeout)
        except requests.RequestException as e:
            log("ERR %s %s attempt %d: %s" % (url, params, attempt, e))
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code in (401, 403, 429) or "captcha" in r.text[:2000].lower():
            BLOCKED.append({"url": r.url, "status": r.status_code, "body": r.text[:300]})
            raise Blocked("%s -> %s" % (r.url, r.status_code))
        if r.status_code >= 500:
            log("HTTP %d %s attempt %d" % (r.status_code, r.url, attempt))
            time.sleep(5 * (attempt + 1))
            continue
        return r
    return None


def store(rel, r, dataset_name, original_url, frequency="", cov_start="", cov_end="", unit="", notes=""):
    """Save response bytes unchanged and append manifest entry."""
    path = RAW / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = r.content
    path.write_bytes(data)
    rel_posix = path.relative_to(RAW).as_posix()
    entry = {"file": rel_posix, "organization": "CAPMAS", "dataset_name": dataset_name,
             "original_url": original_url, "download_url": r.url,
             "host": r.url.split("/")[2],
             "retrieval_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
             "http_status": r.status_code, "content_type": r.headers.get("Content-Type", ""),
             "frequency": frequency, "coverage_start": cov_start, "coverage_end": cov_end,
             "unit": unit, "notes": notes}
    manifest[:] = [m for m in manifest if m["file"] != rel_posix]
    manifest.append(entry)
    _known.add(rel_posix)
    return path


def fetch_json(rel, url, params, dataset_name, original_url, **kw):
    path = RAW / rel
    if path.exists() and path.relative_to(RAW).as_posix() in _known:
        return json.loads(path.read_bytes().decode("utf-8"))
    r = get(url, params)
    if r is None or r.status_code != 200:
        log("FAIL %s %s -> %s" % (url, params, None if r is None else r.status_code))
        return None
    store(rel, r, dataset_name, original_url, **kw)
    try:
        return r.json()
    except ValueError:
        log("NONJSON %s" % url)
        return None


# ---------------------------------------------------------------- stages
def stage_catalog():
    fetch_json("api/catalog/subject.json", API + "/api/Subject", None,
               "CAPMAS subject catalogue", SITE + "/", notes="api/Subject (locale: en)")
    fetch_json("api/catalog/governorate.json", API + "/api/Governorate", None,
               "CAPMAS governorate lookup", SITE + "/", notes="api/Governorate")
    for sub, main in SUBSUBJECTS.items():
        fetch_json("api/catalog/subsubject_%d.json" % sub,
                   API + "/api/Subject/SubSubjectWithIndicator/%d" % sub, None,
                   "CAPMAS sub-subject %d publications & indicators" % sub,
                   SITE + "/data/mainSubject/%d/subSubject/%d" % (main, sub))
    save_manifest()


def indicator_list():
    out = []
    for sub, main in SUBSUBJECTS.items():
        d = json.loads((RAW / ("api/catalog/subsubject_%d.json" % sub)).read_bytes().decode("utf-8"))["data"]
        for p in d["publicationWithIndicators"]:
            if p["id"] in INDICATOR_PUBS and INDICATOR_PUBS[p["id"]] == sub:
                for ind in p["indicators"]:
                    out.append((main, sub, p["id"], ind["indicatorId"]))
    return out


def stage_indicators():
    inds = indicator_list()
    log("indicators to harvest: %d" % len(inds))
    for n, (main, sub, pub, iid) in enumerate(inds):
        page = SITE + "/data/mainSubject/%d/subSubject/%d/data-visualization/%d" % (main, sub, iid)
        try:
            fetch_json("api/indicators/pub%d/ind_%d_details.json" % (pub, iid),
                       API + "/api/Indicator/IndicatorDetails",
                       {"indicatorId": iid, "publicationId": pub},
                       "CAPMAS indicator %d metadata (publication %d)" % (iid, pub), page)
            fetch_json("api/indicators/pub%d/ind_%d_data.json" % (pub, iid),
                       API + "/api/Indicator/IndicatorFilter",
                       {"IndicatorId": iid, "SubSubjectId": sub},
                       "CAPMAS indicator %d data (publication %d)" % (iid, pub), page)
        except Blocked as e:
            log("BLOCKED %s" % e)
            break
        if n % 20 == 0:
            save_manifest()
            log("progress %d/%d" % (n, len(inds)))
    save_manifest()


def stage_population():
    gov = json.loads((RAW / "api/catalog/governorate.json").read_bytes().decode("utf-8"))["data"]
    page = SITE + "/"  # population clock widget on the CAPMAS site
    dates = ["%d-01-01" % y for y in range(2018, 2027)]
    try:
        for d in dates:
            fetch_json("api/population/egypt_%s.json" % d, API + "/api/EgyptPopulation", {"date": d},
                       "CAPMAS population clock - Egypt", page, frequency="A", cov_start=d, cov_end=d,
                       unit="persons", notes="api/EgyptPopulation?date=; population clock estimate")
        for g in sorted(gov, key=lambda x: x["id"]):
            gid = g["id"]
            fetch_json("api/population/gov_%d_minmax.json" % gid, API + "/api/GovernoratePopulation/MinAndMaxDate",
                       {"governorateId": gid}, "CAPMAS population clock - available dates", page)
            for d in dates:
                fetch_json("api/population/gov_%d_%s.json" % (gid, d), API + "/api/GovernoratePopulation",
                           {"date": d, "governorateId": gid},
                           "CAPMAS population clock - governorate", page, frequency="A",
                           cov_start=d, cov_end=d, unit="persons",
                           notes="api/GovernoratePopulation?date=&governorateId=; population clock estimate")
            save_manifest()
    except Blocked as e:
        log("BLOCKED %s" % e)
    save_manifest()


def stage_publications():
    for pub, (min_year, want_pdf, latest_only) in FILE_PUBS.items():
        page = SITE + "/publications/%d" % pub
        try:
            meta = fetch_json("api/publications/pub%d/publication.json" % pub, API + "/api/Publication/%d" % pub,
                              None, "CAPMAS publication %d metadata" % pub, page)
            per = fetch_json("api/publications/pub%d/periods.json" % pub, API + "/api/Publication/PublicationPeriods",
                             {"publicationId": pub}, "CAPMAS publication %d periods" % pub, page)
            if not per:
                continue
            periods = [p for p in per["data"] if p["year"] and p["year"] >= min_year]
            periods.sort(key=lambda p: (p["year"], p["quarter"] or 0, p["month"] or 0))
            if latest_only:
                periods = periods[-1:]
            pname = ""
            try:
                pname = meta["data"]["publicationTranslations"][0]["name"]
            except Exception:
                try:
                    pname = meta["data"]["name"]
                except Exception:
                    pass
            for p in periods:
                tag = "%d" % p["year"] + ("_q%d" % p["quarter"] if p["quarter"] else "") + ("_m%02d" % p["month"] if p["month"] else "")
                params = {"PublicationId": pub, "Year": p["year"]}
                if p["month"]:
                    params["Month"] = p["month"]
                if p["quarter"]:
                    params["Quarter"] = p["quarter"]
                det = fetch_json("api/publications/pub%d/detail_%s.json" % (pub, tag),
                                 API + "/api/Publication/SearchPublicationDetail", params,
                                 "CAPMAS publication %d detail %s" % (pub, tag), page)
                if not det or not det.get("data"):
                    continue
                dd = det["data"]
                files = []
                for f in dd.get("publicationDetailsFiles") or []:
                    u = f.get("fileUrl") or f.get("url") or f.get("path")
                    if u:
                        files.append((f.get("fileType"), u))
                if dd.get("excelUrl"):
                    files.append((1, dd["excelUrl"]))
                has_excel = any(t == 1 for t, _ in files)
                if dd.get("pdfUrl") and want_pdf and not has_excel:
                    files.append((2, dd["pdfUrl"]))
                if not want_pdf or has_excel:
                    files = [f for f in files if f[0] == 1]
                seen = set()
                for k, (ftype, u) in enumerate(files):
                    if u in seen:
                        continue
                    seen.add(u)
                    ext = u.rsplit(".", 1)[-1].lower()
                    rel = "publications/pub%d/pub%d_%s_%d.%s" % (pub, pub, tag, k, ext)
                    if (RAW / rel).exists() and rel in _known:
                        continue
                    r = get(API + "/api/MediaUploader/download", {"url": u.lstrip("/"), "fileName": Path(rel).name}, timeout=300)
                    if r is None or r.status_code != 200:
                        log("FAIL file %s -> %s" % (u, None if r is None else r.status_code))
                        continue
                    store(rel, r, "%s %s" % (pname, dd.get("studyPeriodAsString") or tag), page,
                          frequency="", cov_start=str(p["year"]), cov_end=str(p["year"]),
                          notes="file %s; releaseDate %s" % (u, dd.get("releaseDate")))
                    log("saved %s (%d bytes)" % (rel, len(r.content)))
                save_manifest()
        except Blocked as e:
            log("BLOCKED %s" % e)
            break
    save_manifest()


if __name__ == "__main__":
    stages = sys.argv[1:] or ["catalog", "indicators", "population", "publications"]
    for s in stages:
        log("=== stage %s" % s)
        globals()["stage_" + s]()
    if BLOCKED:
        (RAW / "_blocked.json").write_text(json.dumps(BLOCKED, indent=1), encoding="utf-8")
    log("done; manifest entries: %d" % len(manifest))
