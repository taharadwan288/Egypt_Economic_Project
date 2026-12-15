"""SQL Server deployment + loading.

* SQL scripts are executed with sqlcmd (the same way a DBA would run them); output -> logs/sql_<script>.log
* Observations are bulk-inserted into staging.Observation_Stage (pyodbc fast_executemany) under a new
  audit.ETL_Run_Log row, then dbo.usp_Load_<Fact> MERGEs them into the fact tables (transaction per fact).
* Duplicate-import prevention: MERGE on the natural key + a SHA-256 of each fact batch in audit.Import_History;
  an identical batch already imported successfully is skipped.
* The 31 legacy SQLite tables are copied verbatim to staging.legacy_<table>.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pyodbc

from src.config import LOGS, RAW, ROOT, SQL_DIR, load_settings
from src.sources import legacy
from src.tidy import STAGE_COLUMNS

log = logging.getLogger("egypt_economic_db")
FACTS = ["Fact_Wages", "Fact_Labor_Force", "Fact_Inflation", "Fact_Poverty", "Fact_Migration", "Fact_Remittances",
         "Fact_Interest_Rates", "Fact_Exchange_Rates", "Fact_Commodity_Prices", "Fact_Informal_Sector", "Fact_Population"]
DDL_SCRIPTS = ["01_Create_Database.sql", "02_Create_Schemas.sql", "03_Create_Dimensions.sql", "04_Create_Fact_Tables.sql",
               "05_Create_Staging_Tables.sql", "06_Create_Indexes.sql", "07_Create_Relationships.sql", "procs/usp_Load_Facts.sql",
               "08_Load_Dimension_Data.sql"]


def conn_str(s: dict, database: str | None = None) -> str:
    base = f"DRIVER={{{s['driver']}}};SERVER={s['server']};DATABASE={database or s['database_name']};Encrypt={s['encrypt']};TrustServerCertificate=yes;"
    return base + ("Trusted_Connection=yes;" if s["trusted_connection"] else f"UID={s['username']};PWD={s['password']};")


def connect(database: str | None = None) -> pyodbc.Connection:
    return pyodbc.connect(conn_str(load_settings(), database), autocommit=False)


def sqlcmd(script: Path | str, database: str | None = None) -> tuple[int, str]:
    """Run a .sql file with sqlcmd. Returns (exit code, output)."""
    s = load_settings()
    script = Path(script)
    exe = shutil.which("sqlcmd") or "sqlcmd"
    cmd = [exe, "-S", s["server"], "-b", "-C", "-I", "-f", "65001", "-i", str(script)]
    cmd += ["-E"] if s["trusted_connection"] else ["-U", s["username"], "-P", s["password"]]
    if database:
        cmd += ["-d", database]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    LOGS.mkdir(exist_ok=True)
    (LOGS / f"sql_{script.stem}.log").write_text(out, encoding="utf-8")
    return p.returncode, out


def deploy_schema(scripts=DDL_SCRIPTS) -> list[dict]:
    res = []
    for sc in scripts:
        rc, out = sqlcmd(SQL_DIR / sc)
        res.append({"script": sc, "exit_code": rc, "errors": [l for l in out.splitlines() if l.startswith("Msg ")][:5]})
        log.info("sqlcmd %-34s exit=%s", sc, rc)
        if rc != 0:
            raise RuntimeError(f"{sc} failed: {res[-1]['errors']}\n{out[-1500:]}")
    return res


def start_run(cn, step: str) -> int:
    cur = cn.cursor()
    cur.execute("INSERT audit.ETL_Run_Log (Pipeline_Step, Status) OUTPUT inserted.Run_ID VALUES (?, 'RUNNING')", step)
    rid = cur.fetchone()[0]; cn.commit()
    return int(rid)


def finish_run(cn, run_id: int, status: str, msg: str, staged=None, ins=None, upd=None, rej=None):
    cn.cursor().execute("""UPDATE audit.ETL_Run_Log SET Status=?, Finished_At=SYSUTCDATETIME(), Message=?, Rows_Staged=?,
                           Rows_Inserted=?, Rows_Updated=?, Rows_Rejected=? WHERE Run_ID=?""", status, msg[:4000], staged, ins, upd, rej, run_id)
    cn.commit()


def _batch_hash(df: pd.DataFrame) -> str:
    cols = [c for c in STAGE_COLUMNS if c not in ("source_file", "notes")]
    b = df[cols].astype(str).sort_values(cols).to_csv(index=False).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def stage_and_merge(stage: pd.DataFrame, run_id: int, force: bool = False) -> pd.DataFrame:
    cn = connect()
    cur = cn.cursor()
    cur.execute("DELETE FROM staging.Observation_Stage WHERE Run_ID <> ?", run_id)   # keep only the current batch
    cn.commit()
    results = []
    for fact in FACTS:
        df = stage[stage.target_fact == fact]
        if df.empty:
            continue
        h = _batch_hash(df)
        cur.execute("""SELECT COUNT(*) FROM audit.Import_History ih JOIN audit.ETL_Run_Log r ON r.Run_ID = ih.Run_ID
                       WHERE ih.Target_Table = ? AND ih.Content_SHA256 = ? AND r.Status IN ('SUCCESS','PARTIAL')""", f"dbo.{fact}", h)
        if cur.fetchone()[0] and not force:
            log.info("%-22s identical batch already imported - skipped", fact)
            results.append({"Fact_Table": fact, "Rows_Staged": len(df), "Rows_Inserted": 0, "Rows_Updated": 0,
                            "Rows_Unchanged": len(df), "Rows_Rejected": 0, "Skipped": 1})
            continue
        rows = df[STAGE_COLUMNS].copy()
        rows["value"] = rows["value"].astype(float).round(8)
        for c in ("unit", "obs_status", "source_file", "notes", "period_label"):
            rows[c] = rows[c].astype(object).where(rows[c].notna() & (rows[c].astype(str) != ""), None)
        data = [(run_id, *r) for r in rows.itertuples(index=False, name=None)]
        cur.fast_executemany = True
        cur.executemany(f"INSERT staging.Observation_Stage (Run_ID, {', '.join(STAGE_COLUMNS)}) VALUES ({', '.join(['?'] * (len(STAGE_COLUMNS) + 1))})", data)
        cn.commit()
        cur.execute(f"EXEC dbo.usp_Load_{fact} @Run_ID = ?", run_id)
        r = cur.fetchone()
        while cur.nextset():
            pass
        cn.commit()
        cur.execute("UPDATE audit.Import_History SET Content_SHA256 = ?, Source_Code = ? WHERE Run_ID = ? AND Target_Table = ?",
                    h, ",".join(sorted(df.source_code.unique()))[:40], run_id, f"dbo.{fact}")
        cn.commit()
        res = {"Fact_Table": r[0], "Rows_Staged": r[1], "Rows_Inserted": r[2], "Rows_Updated": r[3], "Rows_Unchanged": r[4],
               "Rows_Rejected": r[5], "Skipped": 0}
        log.info("%-22s staged=%7d inserted=%7d updated=%6d unchanged=%7d rejected=%5d", *[res[k] for k in
                 ("Fact_Table", "Rows_Staged", "Rows_Inserted", "Rows_Updated", "Rows_Unchanged", "Rows_Rejected")])
        results.append(res)
    cn.close()
    return pd.DataFrame(results)


# ------------------------------------------------------------------ generic DataFrame -> table (legacy copies, reports)
def _sql_type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "BIT"
    if pd.api.types.is_integer_dtype(s):
        return "BIGINT"
    if pd.api.types.is_float_dtype(s):
        return "FLOAT"
    n = int(s.astype(str).str.len().max() or 1) if len(s) else 1
    return "NVARCHAR(MAX)" if n > 3500 else f"NVARCHAR({max(50, min(4000, n * 2))})"


def write_table(cn, df: pd.DataFrame, schema: str, table: str, replace: bool = True, pk: list[str] | None = None):
    cur = cn.cursor()
    full = f"[{schema}].[{table}]"
    if replace:
        cur.execute(f"IF OBJECT_ID(N'{schema}.{table}', N'U') IS NOT NULL DROP TABLE {full}")
    types = {c: _sql_type(df[c]) for c in df.columns}
    cols = ", ".join(f"[{c}] {types[c]}{' NOT NULL' if pk and c in pk else ''}" for c in df.columns)
    pkc = f", CONSTRAINT [PK_{schema}_{table}] PRIMARY KEY ({', '.join(f'[{c}]' for c in pk)})" if pk else ""
    cur.execute(f"CREATE TABLE {full} ({cols}{pkc})")
    if len(df):
        # build plain Python rows (assigning lists back into a DataFrame would turn None into NaN again)
        conv = []
        for c in df.columns:
            if types[c] == "FLOAT":
                conv.append(lambda v: float(v) if v is not None and pd.notna(v) and np.isfinite(float(v)) else None)
            elif types[c] in ("BIGINT", "BIT"):
                conv.append(lambda v: int(v) if v is not None and pd.notna(v) else None)
            else:
                conv.append(lambda v: str(v) if v is not None and not (isinstance(v, float) and np.isnan(v)) and v is not pd.NA else None)
        rows = [tuple(f(v) for f, v in zip(conv, r)) for r in df.astype(object).itertuples(index=False, name=None)]
        # explicit parameter types: fast_executemany otherwise guesses from the first row (fails on NULL-first columns)
        sizes = []
        for c in df.columns:
            t = types[c]
            if t == "FLOAT":
                sizes.append((pyodbc.SQL_DOUBLE, 0, 0))
            elif t == "BIGINT":
                sizes.append((pyodbc.SQL_BIGINT, 0, 0))
            elif t == "BIT":
                sizes.append((pyodbc.SQL_BIT, 0, 0))
            else:
                n = 0 if "MAX" in t else int(t[t.index("(") + 1:-1])
                sizes.append((pyodbc.SQL_WVARCHAR, n, 0))
        cur.fast_executemany = True
        cur.setinputsizes(sizes)
        cur.executemany(f"INSERT {full} VALUES ({', '.join(['?'] * len(df.columns))})", rows)
    cn.commit()


def copy_legacy_tables() -> list[dict]:
    cn = connect(); out = []
    pks = {"mart_annual_panel": ["year"], "mart_monthly_prices": ["ym"], "dim_country": ["iso3"], "dim_currency": ["currency_code"],
           "dim_wb_indicator": ["indicator_code"], "dim_year": ["year"], "dim_month": ["ym"], "fact_migration": ["row_id"],
           "fact_wfp_price": ["row_id"], "dq_log": ["check_id"]}
    for t in legacy.list_tables():
        df = legacy.read(t)
        write_table(cn, df, "staging", f"legacy_{t}", pk=pks.get(t))
        out.append({"table": t, "rows": len(df), "cols": df.shape[1]})
    # verbatim backup of the original analytical panel BEFORE any integration (created once, never overwritten)
    cur = cn.cursor()
    cur.execute("IF OBJECT_ID(N'analytics.mart_annual_panel_v0_backup', N'U') IS NULL "
                "SELECT * INTO analytics.mart_annual_panel_v0_backup FROM staging.legacy_mart_annual_panel")
    cn.commit(); cn.close()
    return out


def register_sources() -> int:
    """audit.Source_Registry <- config/source_catalog.json + every _manifest.json (one row per file)."""
    cat = json.loads((ROOT / "config" / "source_catalog.json").read_text(encoding="utf-8"))
    by_code = {s["code"]: s for s in cat["sources"] + cat["manual_sources"]}
    folder_src = {"ilostat": None, "imf": None, "worldbank": "WB_WDI", "wb_pip": "WB_PIP", "wfp_hdx": "WFP_HDX", "hdx_population": None}
    rows = []
    for folder, default in folder_src.items():
        mf = RAW / folder / "_manifest.json"
        if not mf.exists():
            continue
        for fn, e in json.loads(mf.read_text(encoding="utf-8")).items():
            code = default
            if folder == "imf":
                code = {"CPI": "IMF_CPI", "ER": "IMF_ER", "MFS_IR": "IMF_MFS_IR", "BOP": "IMF_BOP"}.get(fn.split("_")[1] if fn.count("_") >= 2 else "", None)
                code = code or ("IMF_MFS_IR" if "MFS_IR" in fn else None)
            if folder == "ilostat":
                code = "ILOSTAT_ADM" if "EAR_INEE" in fn else "ILOSTAT_LFS"
            if folder == "hdx_population":
                code = "HDX_COD_PS" if "population" in fn else "HDX_COD_AB"
            if not code:
                continue
            s = by_code[code]
            rows.append((code, s["organization"], f"{s['dataset']} :: {e.get('dataset_name', '')}"[:300], s.get("url"), e.get("download_url"), fn,
                         e.get("sha256"), e.get("bytes"), e.get("publication_date"), e.get("retrieval_utc", "")[:19].replace("T", " ") or None,
                         s.get("frequency"), s.get("geo"), s.get("unit"), s.get("methodology"),
                         s["status"] if e.get("status") != "failed" else "UNAVAILABLE", e.get("error")))
    # original project files + manual sources
    for f in (RAW / "_original_uploads").glob("*"):
        rows.append(("LEGACY_CAPMAS_MIGRATION" if f.suffix == ".db" else "LEGACY_WFP", "Original project upload", f"Original project file {f.name}",
                     None, None, f.name, hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_size, None, None, None, "Egypt", None,
                     "Preserved unchanged in data/raw/_original_uploads", "PARTIALLY_VERIFIED", "Uploaded by the user"))
    for s in cat["manual_sources"]:
        rows.append((s["code"], s["organization"], s["dataset"], s["url"], None, None, None, None, None, None, None, None, None,
                     s.get("manual_steps"), s["status"], s.get("reason")))
    cn = connect(); cur = cn.cursor()
    cur.execute("DELETE FROM audit.Source_Registry")
    cur.executemany("""INSERT audit.Source_Registry (Source_ID, Organization, Dataset_Name, Original_URL, Download_URL, File_Name, File_SHA256,
                       File_Bytes, Publication_Date, Retrieval_Date, Frequency, Geographic_Coverage, Measurement_Unit, Methodology,
                       Verification_Status, Notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    cn.commit(); cn.close()
    return len(rows)


def _s(v):
    """text or None (CSV round-trips turn empty strings into float NaN)."""
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)


def write_dq(dq: pd.DataFrame, run_id: int):
    cn = connect(); cur = cn.cursor()
    cur.executemany("""INSERT audit.Data_Quality_Log (Run_ID, Check_Group, Check_Name, Object_Name, Severity, Result, Rows_Affected, Detail)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    [(run_id, r.Check_Group, r.Check_Name, _s(r.Object_Name), r.Severity, r.Result,
                      None if pd.isna(r.Rows_Affected) else int(r.Rows_Affected), _s(r.Detail)) for r in dq.itertuples()])
    cn.commit(); cn.close()


def query(sql: str, params=None) -> pd.DataFrame:
    cn = connect()
    try:
        cur = cn.cursor()
        cur.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        return pd.DataFrame.from_records(cur.fetchall(), columns=cols)
    finally:
        cn.close()


def backup_database(target_dir: Path) -> Path | None:
    """BACKUP DATABASE to the server's default backup folder, then copy next to the project."""
    cn = pyodbc.connect(conn_str(load_settings(), "master"), autocommit=True)
    cur = cn.cursor()
    # C:\Users\Public is writable by the SQL Server service account AND readable by the current user
    # (the instance's default backup folder is not readable by normal users).
    bdir = r"C:\Users\Public"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bfile = f"{bdir.rstrip(chr(92))}\\Egypt_Economic_DB_{stamp}.bak"
    cur.execute(f"BACKUP DATABASE [Egypt_Economic_DB] TO DISK = N'{bfile}' WITH INIT, COMPRESSION, CHECKSUM, NAME = N'Egypt_Economic_DB full'")
    while cur.nextset():
        pass
    cur.execute(f"RESTORE VERIFYONLY FROM DISK = N'{bfile}' WITH CHECKSUM")
    while cur.nextset():
        pass
    cn.close()
    target_dir.mkdir(parents=True, exist_ok=True)
    try:
        dst = target_dir / Path(bfile).name
        shutil.copy2(bfile, dst)
        return dst
    except OSError as exc:
        log.warning("backup written to %s but could not be copied (%s)", bfile, exc)
        return Path(bfile)
