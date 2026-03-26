#!/bin/bash
# Reset data for a SPECIFIC TABLE only
# This script resets: Audit records, Hive table, and files for one table

set -e  # Exit on error

# Check if table name provided
if [ -z "$1" ]; then
    echo "Usage: ./reset_table.sh <table_name> or <schema.table>"
    echo ""
    echo "Example: ./reset_table.sh test"
    echo "Example: ./reset_table.sh fisheries.catches"
    echo ""
    echo "Available schemas:"
    docker exec trino trino --execute "SHOW SCHEMAS FROM hive" 2>/dev/null | grep -v "WARNING" || echo "  (none)"
    exit 1
fi

TABLE_NAME="$1"
HIVE_DEFAULT_SCHEMA="${HIVE_DEFAULT_SCHEMA:-default}"
HIVE_PREFIX="${HIVE_PREFIX:-hive/}"
if [[ "$TABLE_NAME" == *.* ]]; then
    SCHEMA_NAME="${TABLE_NAME%%.*}"
    TABLE_ONLY="${TABLE_NAME#*.}"
else
    SCHEMA_NAME="$HIVE_DEFAULT_SCHEMA"
    TABLE_ONLY="$TABLE_NAME"
fi

if [[ "$HIVE_PREFIX" != */ ]]; then
    HIVE_PREFIX="${HIVE_PREFIX}/"
fi

echo "=========================================="
echo "RESET TABLE: ${SCHEMA_NAME}.${TABLE_ONLY}"
echo "=========================================="
echo ""
echo "This will delete:"
echo "  - Audit records for table '$TABLE_ONLY'"
echo "  - Hive table '${SCHEMA_NAME}.${TABLE_ONLY}'"
echo "  - Parquet files in ${HIVE_PREFIX}${SCHEMA_NAME}/${TABLE_ONLY}/"
echo "  - CSV files in staging/ and processed/ matching table name"
echo "  - DataHub dataset metadata for '${SCHEMA_NAME}.${TABLE_ONLY}' (if DataHub is running)"
echo ""
read -p "Are you sure? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Starting reset for table: ${SCHEMA_NAME}.${TABLE_ONLY}"
echo ""

# 1. Delete audit records for this table
echo "1/4 Deleting audit records..."
records_deleted=$(docker exec postgres psql -U postgres -d datahub -t -c "DELETE FROM ingestion_audit WHERE table_name = '$TABLE_ONLY'; SELECT COUNT(*) FROM ingestion_audit WHERE table_name = '$TABLE_ONLY';" 2>/dev/null | tail -1 | tr -d ' ')
echo "  Deleted audit records for '$TABLE_ONLY'"

# 2. Drop Hive table
echo "2/4 Dropping Hive table..."
docker exec trino trino --execute "DROP TABLE IF EXISTS hive.\"${SCHEMA_NAME}\".\"${TABLE_ONLY}\"" 2>/dev/null \
    && echo "  Dropped table: ${SCHEMA_NAME}.${TABLE_ONLY}" \
    || echo "  Table doesn't exist"

# 3. Delete Parquet files from hive
echo "3/4 Deleting Parquet files from hive..."
docker exec minio sh -c "rm -rf /bucket_data/data/${HIVE_PREFIX}${SCHEMA_NAME}/${TABLE_ONLY}/ 2>/dev/null" \
    && echo "  Deleted: ${HIVE_PREFIX}${SCHEMA_NAME}/${TABLE_ONLY}/" \
    || echo "  No files found"

# 4. Delete CSV files from staging and processed
echo "4/5 Deleting CSV files from staging and processed..."
docker exec minio sh -c "rm -rf /bucket_data/data/staging/${SCHEMA_NAME}/${TABLE_ONLY} /bucket_data/data/staging/${TABLE_ONLY} 2>/dev/null" \
    && echo "  Deleted staging files for '${TABLE_ONLY}'" \
    || echo "  No staging files found"
docker exec minio sh -c "rm -rf /bucket_data/data/processed/${SCHEMA_NAME}/${TABLE_ONLY} /bucket_data/data/processed/${TABLE_ONLY} 2>/dev/null" \
    && echo "  Deleted processed files for '${TABLE_ONLY}'" \
    || echo "  No processed files found"

# 5. Delete DataHub dataset metadata
echo "5/5 Deleting DataHub dataset metadata..."
GMS_CONTAINER=$(docker ps --format "{{.Names}}" | grep datahub-gms | head -1)
if [ -z "$GMS_CONTAINER" ]; then
    echo "  DataHub GMS container not found (skipping)"
else
    DATAHUB_URN="urn:li:dataset:(urn:li:dataPlatform:hive,${SCHEMA_NAME}.${TABLE_ONLY},PROD)"
    docker exec "$GMS_CONTAINER" curl -s -X POST 'http://localhost:8080/entities?action=delete' \
        -H 'Content-Type: application/json' \
        --data-raw "{\"urn\":\"$DATAHUB_URN\"}" 2>/dev/null \
        && echo "  Deleted DataHub dataset: $DATAHUB_URN" \
        || echo "  DataHub delete failed (dataset may not exist)"
fi

echo ""
echo "=========================================="
echo "RESET COMPLETE FOR: ${SCHEMA_NAME}.${TABLE_ONLY}"
echo "=========================================="
echo ""
echo "Summary:"
echo "  Audit records for '$TABLE_ONLY': $records_deleted"
echo "  Hive table: Dropped"
echo "  Parquet files (hive/): Deleted"
echo "  CSV files (staging/processed/): Deleted"
echo "  DataHub dataset: Deleted (if running)"
echo ""
echo "The table has been completely removed. You can re-upload the CSV to re-ingest."
