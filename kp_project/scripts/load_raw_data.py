## Loading raw data from APIs into PostgreSQL with a generic, reusable Python script.
## needs input parameters for API URL, destination schema/table, columns to load, and column types.
    #--api-url https://example/api/products
    #--schema raw
    #--table products
    #--columns id,name,price
    #--types '{"id":"INT","name":"TEXT","price":"NUMERIC"}'

import sys
sys.stdout.reconfigure(line_buffering=True)

import argparse
import json
import logging
from datetime import datetime, timezone

import pandas as pd
import psycopg2
import requests
from psycopg2.extras import execute_values

# ----------------------------------------------------------------------
# Logging, create a timestamp log format
# ----------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True
)
logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Postgres Connection Settings
# (These remain static; your Bash script handles dynamic values)
# ----------------------------------------------------------------------
PG_HOST = "postgres"
PG_DB = "dbt_dev"
PG_USER = "dbt_user"
PG_PASS = "dbt_password"


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def fetch_api_dataframe(api_url: str, columns: list[str]) -> pd.DataFrame:
    """Fetch API JSON and restrict to the provided columns."""
    logger.info("Fetching data from API... api_url=%s", api_url)

    # Calls API with a browser-like User-Agent
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.1 Safari/605.1.15"
        )
    }

    resp = requests.get(api_url, headers=headers, timeout=15)
    resp.raise_for_status()

    # Converts JSON to a DataFrame
    df = pd.DataFrame(resp.json())

    # Validate required columns
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"API missing required columns: {missing}")

    return df[columns]


# Connect to Postgres
def get_pg_conn():
    return psycopg2.connect(
        host=PG_HOST,
        user=PG_USER,
        password=PG_PASS,
        database=PG_DB,
    )


def build_create_table_sql(schema: str, table: str, column_types: dict) -> str:
    """Generate CREATE TABLE DDL using provided types."""
    col_defs = [f'"{col}" {pg_type}' for col, pg_type in column_types.items()]
    cols_sql = ",\n  ".join(col_defs)
    return f'CREATE TABLE "{schema}"."{table}" (\n  {cols_sql}\n);'


def ensure_table(cur, schema, table, column_types):
    """Ensure schema & table exist; create if missing."""
    cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}";')

    cur.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name = %s
        """,
        (schema, table),
    )
    exists = cur.fetchone() is not None

    if not exists:
        logger.info(f'Table "{schema}"."{table}" does not exist — creating...')
        cur.execute(build_create_table_sql(schema, table, column_types))
    else:
        logger.info(f'Table "{schema}"."{table}" already exists — using snapshot append mode.')


def insert_snapshot(cur, df: pd.DataFrame, schema: str, table: str, columns: list[str]):
    """Insert all rows with load_timestamp (snapshot append)."""
    df = df.copy()

    # Serialize dict/list columns to JSON strings
    for col in df.columns:
        # If any value in the column is a dict or list, convert the whole column
        if df[col].apply(lambda x: isinstance(x, (dict, list))).any():
            df[col] = df[col].apply(json.dumps)

    # Snapshot timestamp
    df["load_timestamp"] = datetime.now(timezone.utc)

    insert_columns = columns + ["load_timestamp"]
    col_sql = ", ".join(f'"{c}"' for c in insert_columns)

    insert_sql = f'INSERT INTO "{schema}"."{table}" ({col_sql}) VALUES %s'

    records = [tuple(row) for _, row in df[insert_columns].iterrows()]
    logger.info(f"Appending snapshot with {len(records)} rows...")

    if not records:
        logger.info("Nothing to insert (snapshot was empty).")
        return

    execute_values(cur, insert_sql, records)


def load_to_postgres(df: pd.DataFrame, schema: str, table: str, column_types: dict, columns: list[str]):
    """Load data into Postgres in snapshot (append-only) mode."""
    conn = get_pg_conn()
    try:
        conn.autocommit = False
        cur = conn.cursor()

        ensure_table(cur, schema, table, column_types)

        # Snapshot mode -> append only (no truncate)
        insert_snapshot(cur, df, schema, table, columns)

        conn.commit()
        logger.info("Load complete (snapshot appended).")

    except Exception as exc:
        conn.rollback()
        logger.error(f"Load failed: {exc}")
        raise

    finally:
        conn.close()
        logger.info("PostgreSQL connection closed.")


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Generic Snapshot Loader (append-only).")

    parser.add_argument("--api-url", required=True, help="API endpoint URL")
    parser.add_argument("--schema", required=True, help="Destination schema")
    parser.add_argument("--table", required=True, help="Destination table name")
    parser.add_argument("--columns", required=True, help="Comma-separated list of columns")
    parser.add_argument("--types", required=True, help="JSON dict of column types")

    args = parser.parse_args()

    # Convert comma-separated string → list
    columns = [c.strip() for c in args.columns.split(",") if c.strip()]

    # Parse JSON types from CLI
    column_types = json.loads(args.types)
    column_types["load_timestamp"] = "TIMESTAMP"

    df = fetch_api_dataframe(args.api_url, columns)
    load_to_postgres(df, args.schema, args.table, column_types, columns)


if __name__ == "__main__":
    main()