import pandas as pd
from sqlalchemy import create_engine
from src.db import build_engine

def load_dataframe(df: pd.DataFrame, table_name: str, settings: dict, if_exists: str = "append"):
    if not table_name.replace("_", "").isalnum():
        raise ValueError("Invalid SQL table name")
    engine = build_engine(settings)
    df.to_sql(table_name, engine, if_exists=if_exists, index=False, chunksize=1000)
