#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
sys.stdout.reconfigure(line_buffering=True)

import json
import logging
from datetime import datetime, timezone
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PG_HOST = "postgres"
PG_DB   = "dbt_dev"
PG_USER = "dbt_user"
PG_PASS = "dbt_password"


def pg():
    return psycopg2.connect(
        host=PG_HOST,
        database=PG_DB,
        user=PG_USER,
        password=PG_PASS
    )


def ensure_table(cur, schema, table, col_types):
    cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}";')

    cur.execute("""
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema=%s AND table_name=%s
    """, (schema, table))

    if cur.fetchone() is None:
        cols = ", ".join([f'"{k}" {v}' for k, v in col_types.items()])
        cur.execute(f'CREATE TABLE "{schema}"."{table}" ({cols});')
        logger.info(f"Created table {schema}.{table}")
    else:
        logger.info(f"Table {schema}.{table} already exists")

# Do ot alter table automatically to add missing columns, but log it so we can evolve schema safely
def add_missing_columns(cur, schema, table, col_types):
    """If table exists, ensure all columns exist (safe evolution)."""
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema=%s AND table_name=%s
    """, (schema, table))
    existing = {r[0] for r in cur.fetchall()}

    for col, typ in col_types.items():
        if col not in existing:
            cur.execute(f'ALTER TABLE "{schema}"."{table}" ADD COLUMN "{col}" {typ};')
            logger.info(f'Added column {schema}.{table}."{col}"')


def insert_df(cur, df, schema, table):
    if df.empty:
        logger.info(f"No data to insert into {schema}.{table}")
        return

    df = df.copy()
    df["load_timestamp"] = datetime.now(timezone.utc)

    # convert pandas NaN -> None so psycopg2 inserts NULL
    df = df.where(pd.notnull(df), None)

    cols = list(df.columns)
    sql = f'''
        INSERT INTO "{schema}"."{table}"
        ({",".join([f'"{c}"' for c in cols])})
        VALUES %s
    '''
    execute_values(cur, sql, df.to_records(index=False))
    logger.info(f"Inserted {len(df)} rows into {schema}.{table}")


def flatten_products(products_json):
    rows = []
    for p in products_json:
        basics = p.get("Basics") or {}
        rows.append({
            "RduPrdId": p.get("RduPrdId"),
            "name": basics.get("name"),
            "ActFlg": basics.get("ActFlg"),
            "PrdTp": basics.get("PrdTp"),
        })
    return pd.DataFrame(rows)


def flatten_contracts(contracts_json):
    rows = []
    for c in contracts_json:
        tl = c.get("TradeLine") or {}
        rows.append({
            "RduSecId": c.get("RduSecId"),   # can be None
            "RduPrdId": c.get("RduPrdId"),
            "ExchCd": tl.get("ExchCd"),
            "SegTp": tl.get("SegTp"),
        })
    return pd.DataFrame(rows)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-file", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--table-products", required=True)
    parser.add_argument("--table-contracts", required=True)
    args = parser.parse_args()

    with open(args.json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    df_prod = flatten_products(data.get("products", []))
    df_cont = flatten_contracts(data.get("contracts", []))

    types_products = {
        "RduPrdId": "TEXT PRIMARY KEY",
        "name": "TEXT",
        "ActFlg": "TEXT",
        "PrdTp": "TEXT",
        "load_timestamp": "TIMESTAMP"
    }

    # ✅ duplicates + NULL RduSecId allowed => use surrogate PK
    types_contracts = {
        "id": "BIGSERIAL PRIMARY KEY",
        "RduSecId": "TEXT",
        "RduPrdId": "TEXT",
        "ExchCd": "TEXT",
        "SegTp": "TEXT",
        "load_timestamp": "TIMESTAMP"
    }

    conn = pg()
    conn.autocommit = False
    cur = conn.cursor()

    ensure_table(cur, args.schema, args.table_products, types_products)
    ensure_table(cur, args.schema, args.table_contracts, types_contracts)

    # if tables already exist, ensure new columns exist
    add_missing_columns(cur, args.schema, args.table_products, types_products)
    add_missing_columns(cur, args.schema, args.table_contracts, types_contracts)

    # Simple full refresh load (prevents product PK conflicts)
    cur.execute(f'TRUNCATE TABLE "{args.schema}"."{args.table_products}";')
    cur.execute(f'TRUNCATE TABLE "{args.schema}"."{args.table_contracts}";')

    insert_df(cur, df_prod, args.schema, args.table_products)
    insert_df(cur, df_cont, args.schema, args.table_contracts)

    conn.commit()
    conn.close()
    logger.info("Load completed successfully.")


if __name__ == "__main__":
    main()