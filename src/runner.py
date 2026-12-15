"""Step orchestration used by main.py. Each step is independent and rerunnable."""
from __future__ import annotations

import logging

import pandas as pd

from src.config import PROCESSED, REPORTS, ROOT, SQL_DIR

log = logging.getLogger("egypt_economic_db")


def run(steps: list[str], refresh=False, only=None, force=False) -> bool:
    ok = True
    if "download" in steps:
        from src.sources.downloads import run_all
        res = run_all(use_cache=not refresh, only=only)
        failed = [r for r in res if r.get("status") == "failed"]
        log.info("download: %d files, %d failed", len(res), len(failed))
    if "process" in steps:
        from src.pipeline import process
        from src import sqlgen
        sqlgen.write_all()
        process()
    if "deploy" in steps:
        from src.load_sqlserver import deploy_schema
        deploy_schema()
    if "load" in steps:
        from src import load_sqlserver as L
        stage = pd.read_csv(PROCESSED / "stage_observations.csv.gz", dtype=str, keep_default_na=False)
        stage["value"] = stage["value"].astype(float)
        cn = L.connect()
        run_id = L.start_run(cn, "load: staging -> facts")
        try:
            res = L.stage_and_merge(stage, run_id, force=force)
            res.to_csv(REPORTS / "load_results.csv", index=False)
            dq = pd.read_csv(REPORTS / "dq_prechecks.csv")
            L.write_dq(dq, run_id)
            leg = L.copy_legacy_tables()
            pd.DataFrame(leg).to_csv(REPORTS / "legacy_tables_copied.csv", index=False)
            n = L.register_sources()
            rej = int(res.Rows_Rejected.sum())
            status = "SUCCESS" if rej == 0 else "PARTIAL"
            L.finish_run(cn, run_id, status, f"{len(leg)} legacy tables copied; {n} registry rows", int(res.Rows_Staged.sum()),
                         int(res.Rows_Inserted.sum()), int(res.Rows_Updated.sum()), rej)
            log.info("load finished: %s (run %d)", status, run_id)
        except Exception as exc:
            L.finish_run(cn, run_id, "FAILED", str(exc))
            raise
        finally:
            cn.close()
    if "analytics" in steps:
        from src.load_sqlserver import sqlcmd
        for sc in ("09_Create_Analytical_Views.sql", "13_Database_Validation.sql", "10_Data_Quality_Queries.sql",
                   "11_Exploratory_SQL_Queries.sql", "12_Research_Analysis_Queries.sql"):
            rc, out = sqlcmd(SQL_DIR / sc)
            log.info("sqlcmd %-36s exit=%s", sc, rc)
            ok &= rc == 0
    if "report" in steps:
        from src import reporting
        reporting.build_all()
    if "backup" in steps:
        from src.load_sqlserver import backup_database
        p = backup_database(ROOT / "database" / "backups")
        log.info("backup: %s", p)
    return ok
