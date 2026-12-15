"""Polite, rerunnable downloader that never destroys raw data.

* Every download is written to data/raw/<source>/<filename>.
* If the file already exists with the same bytes -> status 'unchanged' (no rewrite).
* If it exists with different bytes -> the old file is moved to
  data/raw/<source>/_archive/<stem>__<timestamp><ext> before the new one is written,
  so earlier vintages are preserved.
* A per-folder _manifest.json and a global logs/download_log.csv record URL,
  retrieval time (UTC), size and SHA-256 for every attempt (including failures).
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

# Honest, generic client name (no personal data).
USER_AGENT = "EgyptEconomicResearch/1.0 (academic research; python-requests)"
MANIFEST = "_manifest.json"
LOG_FIELDS = ["retrieval_utc", "source", "dataset", "file", "status", "http_status",
              "bytes", "sha256", "download_url", "error"]


class RetryableHTTPError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, min=2, max=40),
       retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout, RetryableHTTPError)),
       reraise=True)
def http_get(url: str, params: dict | None = None, timeout: int = 180) -> requests.Response:
    r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
    if r.status_code in (429, 500, 502, 503, 504):
        raise RetryableHTTPError(f"HTTP {r.status_code} for {r.url}")
    return r


def _load_manifest(folder: Path) -> dict:
    p = folder / MANIFEST
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _save_manifest(folder: Path, m: dict) -> None:
    (folder / MANIFEST).write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")


def _log(log_csv: Path, row: dict) -> None:
    log_csv.parent.mkdir(parents=True, exist_ok=True)
    new = not log_csv.exists()
    with log_csv.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in LOG_FIELDS})


def fetch(url: str, folder: Path, filename: str, *, source: str, dataset: str, log_csv: Path,
          params: dict | None = None, page_url: str | None = None, meta: dict | None = None,
          min_bytes: int = 64, use_cache: bool = True, expect: bytes | None = None,
          pause: float = 0.7) -> dict:
    """Download one file. Returns the manifest entry (with 'status')."""
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / filename
    manifest = _load_manifest(folder)
    if use_cache and dest.exists() and filename in manifest and manifest[filename].get("status") in ("downloaded", "unchanged", "updated"):
        e = dict(manifest[filename]); e["status_this_run"] = "cached"
        return e
    entry = {"file": filename, "source": source, "dataset_name": dataset, "original_url": page_url or url,
             "download_url": url, "params": params or {}, "retrieval_utc": utc_now(), **(meta or {})}
    try:
        r = http_get(url, params=params)
        entry["download_url"] = r.url
        entry["http_status"] = r.status_code
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]!r}")
        body = r.content
        if len(body) < min_bytes:
            raise RuntimeError(f"response too small ({len(body)} bytes): {body[:200]!r}")
        if expect is not None and not body.lstrip(b"\xef\xbb\xbf").lstrip().startswith(expect):
            raise RuntimeError(f"unexpected content start: {body[:120]!r}")
        digest = sha256_bytes(body)
        if dest.exists():
            old = dest.read_bytes()
            if sha256_bytes(old) == digest:
                status = "unchanged"
            else:
                arch = folder / "_archive"; arch.mkdir(exist_ok=True)
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                shutil.move(str(dest), str(arch / f"{dest.stem}__{ts}{dest.suffix}"))
                dest.write_bytes(body)
                status = "updated"
        else:
            dest.write_bytes(body)
            status = "downloaded"
        entry.update(status=status, bytes=len(body), sha256=digest,
                     content_type=r.headers.get("Content-Type", ""))
    except Exception as exc:  # noqa: BLE001 - we log and continue with other sources
        entry.update(status="failed", error=str(exc)[:500])
    manifest[filename] = entry
    _save_manifest(folder, manifest)
    _log(log_csv, {**entry, "file": filename, "error": entry.get("error", "")})
    entry["status_this_run"] = entry["status"]
    time.sleep(pause)
    return entry
