"""Egypt Economic Database pipeline - command line entry point.

  python main.py --check            configuration + folders
  python main.py --db-check         test the SQL Server connection
  python main.py --download         download all automated sources (cached; --refresh to re-download)
  python main.py --process          parse + clean + validate -> data/processed, sql/08
  python main.py --deploy           run sql/01..08 (+ load procedures) with sqlcmd
  python main.py --load             stage + MERGE into facts, copy legacy tables, registry, DQ log
  python main.py --analytics        sql/09 (mart + views), 13 (validation), 10 (DQ queries)
  python main.py --report           coverage / quality / missing-data reports + data dictionary
  python main.py --backup           BACKUP DATABASE -> database/backups
  python main.py --all              everything above in order
"""
import argparse
import logging
import sys

from src.config import ROOT, load_settings
from src.logger import setup_logger


def main():
    ap = argparse.ArgumentParser(description="Egypt Economic Database pipeline")
    for f in ("check", "db-check", "download", "refresh", "process", "deploy", "load", "analytics", "report", "backup", "all", "force"):
        ap.add_argument(f"--{f}", action="store_true")
    ap.add_argument("--only", nargs="*", help="download only these sources (ilostat worldbank wb_pip imf hdx undesa)")
    a = ap.parse_args()
    log = setup_logger(ROOT / "logs" / "pipeline.log")
    settings = load_settings(ROOT)
    for folder in ("data/raw", "data/processed", "data/reports", "logs", "outputs", "database/backups"):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)

    if a.check:
        log.info("Configuration loaded; database = %s on %s", settings["database_name"], settings["server"])
        print("Project check completed successfully."); return
    if a.db_check:
        from src.db import test_connection
        test_connection(settings); print("SQL Server connection successful."); return

    from src import runner
    steps = [s for s in ("download", "process", "deploy", "load", "analytics", "report", "backup") if a.all or getattr(a, s)]
    if not steps:
        ap.print_help(); return
    ok = runner.run(steps, refresh=a.refresh, only=a.only, force=a.force)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    logging.captureWarnings(True)
    main()
