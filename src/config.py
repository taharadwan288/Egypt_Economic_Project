import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "data" / "reports"
LOGS = ROOT / "logs"
SQL_DIR = ROOT / "sql"
DOWNLOAD_LOG = LOGS / "download_log.csv"
LEGACY_SQLITE = RAW / "_original_uploads" / "egypt_economic_gap.db"


def load_settings(project_root: Path = ROOT) -> dict:
    load_dotenv(project_root / ".env")
    return {
        "driver": os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server"),
        "server": os.getenv("DB_SERVER", "localhost"),
        "database_name": os.getenv("DB_NAME", "Egypt_Economic_DB"),
        "trusted_connection": os.getenv("DB_TRUSTED_CONNECTION", "yes").lower() == "yes",
        "username": os.getenv("DB_USERNAME", ""),
        "password": os.getenv("DB_PASSWORD", ""),
        "encrypt": os.getenv("DB_ENCRYPT", "no"),
    }
