from sqlalchemy import create_engine, text
from urllib.parse import quote_plus

def build_engine(settings):
    if settings["trusted_connection"]:
        params = (
            f"DRIVER={{{settings['driver']}}};"
            f"SERVER={settings['server']};"
            f"DATABASE={settings['database_name']};"
            "Trusted_Connection=yes;"
            f"Encrypt={settings['encrypt']};"
            "TrustServerCertificate=yes;"
        )
    else:
        params = (
            f"DRIVER={{{settings['driver']}}};"
            f"SERVER={settings['server']};"
            f"DATABASE={settings['database_name']};"
            f"UID={settings['username']};PWD={settings['password']};"
            f"Encrypt={settings['encrypt']};"
            "TrustServerCertificate=yes;"
        )
    connection_url = "mssql+pyodbc:///?odbc_connect=" + quote_plus(params)
    return create_engine(connection_url, pool_pre_ping=True)

def test_connection(settings):
    engine = build_engine(settings)
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
