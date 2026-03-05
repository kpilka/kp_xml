#!/usr/bin/env bash
set -euo pipefail

# ------------------------------------------------------------------------------
# Simplified ETD JSON → PostgreSQL loader
# - Expects simplified JSON at: /workspace/etl/output/etd_simplified_YYYY-MM-DD.json
# - Runs: scripts/load_simplified_json.py
# - Optional: pass date as first argument (YYYY-MM-DD). Defaults to today.
# ------------------------------------------------------------------------------

BASE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPTS_DIR="$BASE_DIR/scripts"
OUTPUT_DIR="$BASE_DIR/output"

DATE="${1:-$(date +%Y-%m-%d)}"
#JSON_FILE="$OUTPUT_DIR/etd_simplified_${DATE}.json"
JSON_FILE="$OUTPUT_DIR/etd.json"

echo "🚀 LOADING SIMPLIFIED ETD JSON INTO POSTGRES"
echo "-----------------------------------------------"
echo "📁 BASE_DIR:     $BASE_DIR"
echo "📁 SCRIPTS_DIR:  $SCRIPTS_DIR"
echo "📁 OUTPUT_DIR:   $OUTPUT_DIR"
echo "📄 JSON_FILE:    $JSON_FILE"
echo ""

# Safety check: JSON exists
if [ ! -f "$JSON_FILE" ]; then
  echo "❌ ERROR: Simplified JSON file not found:"
  echo "   $JSON_FILE"
  echo "   Tip: run the XML → JSON step first:"
  echo "   ./xml_to_json.sh YYYY-MM-DD"
  exit 1
fi

# Load into Postgres
echo "📦 Loading into PostgreSQL..."
echo "-----------------------------------------------"

python "$SCRIPTS_DIR/json_to_pg.py" \
  --json-file "$JSON_FILE" \
  --schema raw \
  --table-products etd_products_simple \
  --table-contracts etd_contracts_simple

echo ""
echo "🎉 SIMPLIFIED ETD JSON LOAD COMPLETED"
echo "-----------------------------------------------"
echo "Loaded tables:"
echo "  raw.etd_products_simple"
echo "  raw.etd_contracts_simple"
echo "Snapshot date: $DATE"
echo ""