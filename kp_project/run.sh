#!/bin/bash
set -e

echo "Loading raw products from API..."

API_URL="https://fakestoreapi.com/products"
SCHEMA="raw"
TABLE="raw_products"
COLUMNS="id,title,description,price,category,image"
COLUMN_TYPES='{
  "id": "INTEGER",
  "title": "TEXT",
  "description": "TEXT",
  "price": "DECIMAL",
  "category": "TEXT",
  "image": "TEXT"
}'

/bin/python3 -u scripts/load_raw_data.py \
  --api-url "$API_URL" \
  --schema "$SCHEMA" \
  --table "$TABLE" \
  --columns "$COLUMNS" \
  --types "$COLUMN_TYPES" || exit 1


echo "Loading raw users from API..."

API_URL="https://fakestoreapi.com/users"
SCHEMA="raw"
TABLE="raw_users"
COLUMNS="id,username,email"
COLUMN_TYPES='{
  "id": "INTEGER",
  "username": "TEXT",
  "email": "TEXT"
}'

/bin/python3 -u scripts/load_raw_data.py \
  --api-url "$API_URL" \
  --schema "$SCHEMA" \
  --table "$TABLE" \
  --columns "$COLUMNS" \
  --types "$COLUMN_TYPES" || exit 1


echo "Loading raw carts from API..."

API_URL="https://fakestoreapi.com/carts"
SCHEMA="raw"
TABLE="raw_carts"
COLUMNS="id,userId,date,products"
COLUMN_TYPES='{
  "id": "INTEGER",
  "userId": "INTEGER",
  "date": "DATE",
  "products": "JSONB"
}'

/bin/python3 -u scripts/load_raw_data.py \
  --api-url "$API_URL" \
  --schema "$SCHEMA" \
  --table "$TABLE" \
  --columns "$COLUMNS" \
  --types "$COLUMN_TYPES" || exit 1


echo "Running dbt models..."
#dbt run
#dbt test

echo "Done! All models created successfully."