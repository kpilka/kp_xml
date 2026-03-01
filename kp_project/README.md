
# 🧩 Data Engineering Case – FakeStore API → PostgreSQL → dbt (Stage → Mart)

A minimal but meaningful data pipeline that fetches data from the https://fakestoreapi.com/, persists **append‑only snapshots** in PostgreSQL (`stage` schema), and builds analytics‑ready outputs with **dbt** in the `mart` schema.

The focus is on **clarity and good decisions** over completeness:
- Lightweight ingestion script
- Snapshot-style persistence (no truncate)
- Sensible dbt models & tests
- Clean README explaining design choices & trade-offs

---

## 📦 Pipeline Overview

1. **Fetch** data from multiple FakeStore API endpoints  
2. **Store** append‑only snapshots to PostgreSQL tables in the **`stage`** schema  
   (each run appends new rows with a `load_timestamp`)  
3. **Transform** the data using **dbt** into cleaned, **mart‑ready** tables in the `mart` schema  
4. **Explain** how to run, assumptions, shortcuts, and improvement ideas

Orchestration is a simple shell script (`run.sh`), easily schedulable via cron, Airflow, ADF, or K8s CronJobs.

---

## 🚀 Features

- Fetch JSON from any API  
- Validate expected columns before loading  
- Auto‑serialize nested `dict`/`list` fields to JSON strings  
- Auto‑create schema & table if missing  
- **Append‑only snapshots** (no truncate): every load adds `load_timestamp`  
- Fast bulk insert with `execute_values`  
- Parameterized CLI  
- Clear, timestamped logging suitable for Docker/Airflow/CI

---

## 🧩 Running the Pipeline

### 1) Run everything (all loads + dbt)

```bash
./run.sh
```

This will:

- Load **products** → `stage.raw_products`
- Load **users**    → `stage.raw_users`
- Load **carts**    → `stage.raw_carts`
- Run `dbt run` to build **mart** models
- Run `dbt test` to test **mart** models

### 2) Run a single ingestion manually

```bash
python3 scripts/load_raw_data.py   --api-url "https://fakestoreapi.com/products"   --schema "stage"   --table "raw_products"   --columns "id,title,description,price,category,image"   --types '{"id":"INTEGER","title":"TEXT","description":"TEXT","price":"DECIMAL","category":"TEXT","image":"TEXT"}'
```

---

## ⚙️ Script Parameters

### `--api-url`
API endpoint URL.

### `--schema`
Destination schema (`stage`).

### `--table`
Table name in the schema.

### `--columns`
Comma-separated list of expected API columns.

### `--types`
JSON mapping of column names to PostgreSQL types.

**Note:** The loader automatically adds `load_timestamp TIMESTAMP`.

---

## 🔄 Snapshot Ingestion (No Truncate)

- Each run appends fresh data with `load_timestamp`
- No destructive operations
- Perfect for audits, time-travel, ML features, and SCD-like behavior

Example latest snapshot pattern:

```sql
with ranked as (
  select *, row_number() over (partition by id order by load_timestamp desc) as rn
  from {{ source('raw_data', 'raw_products') }}
)
select * from ranked where rn = 1;
```

---

## 🧱 dbt Project Structure

```
models/
  sources.yml
  stage/
    stage_users.sql
    stage_products.sql
    stage_carts.sql
    stage_schema.yml
  mart/
    user_total_spend.sql
    user_cart_date_spend.sql
    mart_schema.yml
```

---

## 🧪 Example Source Tests (Snapshots)

```yaml
version: 2

sources:
  - name: raw_data
    schema: stage
    tables:
      - name: raw_products
        columns:
          - name: id
            tests: [not_null]
          - name: load_timestamp
            tests: [not_null]
        tests:
          - unique:
              column_name: "id || '-' || load_timestamp"
```

---
## Postgres
 
 PGPASSWORD=dbt_password psql -h postgres -U dbt_user -d dbt_dev

List schemas
\dn

List tables in your mart schema
\dt mart.*

---

## 🧠 Assumptions & Shortcuts

- Local Postgres used (cloud-ready)  
- Snapshot append ingestion (`load_timestamp`)  
- Schemas are auto-created  
- APIs small enough for in-memory loads  
- No FakeStore authentication needed  
- Pipeline compatible with Airflow/ADF/cron

---

## 🛠️ Improvements With More Time

- Retries and backoff for APIs  
- dbt freshness via `loaded_at_field: load_timestamp`  
- Anomaly detection on volume deltas  
- More dbt tests (regex, accepted values, relationships)  
- Partitioned lakehouse storage for long-term history

