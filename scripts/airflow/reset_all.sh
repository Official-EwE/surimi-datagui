#!/bin/bash
# Reset ALL ingestion data - Complete clean slate
# This script resets: Audit table, Hive tables, MinIO buckets, and DataHub metadata

set -e  # Exit on error

echo "=========================================="
echo "COMPLETE RESET - ALL INGESTION DATA"
echo "=========================================="
echo ""
echo "This will delete:"
echo "  - All audit records in PostgreSQL"
echo "  - All Hive tables in Trino"
echo "  - All Parquet files in hive/ bucket"
echo "  - All files in staging/ bucket"
echo "  - All files in processed/ bucket"
echo "  - DataHub metadata (if applicable)"
echo ""
read -p "Are you sure? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Starting complete reset..."
echo ""

# 1. Clear PostgreSQL audit table
echo "1/6 Clearing audit table..."
docker exec postgres psql -U postgres -d datahub -c "TRUNCATE ingestion_audit;" 2>/dev/null || echo "  (Audit table doesn't exist or already empty)"

# 2. Drop all Hive tables (across all schemas)
echo "2/6 Dropping Hive tables..."
trino_catalog="${TRINO_CATALOG:-hive}"
schemas=$(docker exec trino trino --execute "SHOW SCHEMAS FROM ${trino_catalog}" 2>/dev/null | tr -d '"' | grep -v -E '^(WARNING|Schema|schema|--+|\([0-9]+ rows?\))$' | sed '/^$/d' || true)
drop_count=0
if [ -n "$schemas" ]; then
    for schema in $schemas; do
        if [ "$schema" = "information_schema" ] || [ "$schema" = "sys" ]; then
            continue
        fi
        tables=$(docker exec trino trino --execute "SHOW TABLES FROM ${trino_catalog}.\"${schema}\"" 2>/dev/null | tr -d '"' | grep -v -E '^(WARNING|Table|table|--+|\([0-9]+ rows?\))$' | sed '/^$/d' || true)
        if [ -n "$tables" ]; then
            for table in $tables; do
                echo "  Dropping table: ${schema}.${table}"
                docker exec trino trino --execute "DROP TABLE IF EXISTS ${trino_catalog}.\"${schema}\".\"${table}\"" 2>/dev/null \
                    && drop_count=$((drop_count + 1)) \
                    || echo "  Failed to drop ${schema}.${table}"
            done
        fi
    done
fi
if [ "$drop_count" -eq 0 ]; then
    echo "  No tables to drop"
fi

# 3. Clear hive bucket contents (Parquet files)
echo "3/6 Clearing Parquet files from hive bucket..."
# Remove all Parquet files and subdirectories, but preserve the hive/ folder structure
docker exec minio sh -c "rm -rf /bucket_data/data/hive/*" 2>/dev/null && echo "  ✓ Parquet files cleared" || echo "  Hive bucket already empty"

# 4. Clear staging bucket contents (preserve folder and _README_Temporary_Processing_Only.txt)
echo "4/6 Clearing staging bucket..."
docker exec minio sh -c "find /bucket_data/data/staging -type f ! -name '_README_Temporary_Processing_Only.txt' -delete 2>/dev/null" || echo "  Staging bucket already empty"

# 5. Clear processed bucket contents (preserve folder and _README_CSV_Archive.txt)
echo "5/6 Clearing processed bucket..."
docker exec minio sh -c "find /bucket_data/data/processed -type f ! -name '_README_CSV_Archive.txt' -delete 2>/dev/null" || echo "  Processed bucket already empty"

# 6. Clear DataHub datasets (soft delete via API)
echo "6/6 Clearing DataHub datasets..."
if scripts/airflow/reset_datahub_datasets_only.sh <<< "yes"; then
    echo "  ✓ DataHub datasets cleared"
else
    echo "  ⚠️  DataHub cleanup skipped or failed"
fi

echo ""
echo "=========================================="
echo "RESET COMPLETE!"
echo "=========================================="
echo ""
echo "Summary:"
docker exec postgres psql -U postgres -d datahub -c "SELECT COUNT(*) as audit_records FROM ingestion_audit;" 2>/dev/null || echo "Audit table: N/A"
echo ""
echo "Hive tables:"
schemas=$(docker exec trino trino --execute "SHOW SCHEMAS FROM ${trino_catalog}" 2>/dev/null | tr -d '"' | grep -v -E '^(WARNING|Schema|schema|--+|\([0-9]+ rows?\))$' | sed '/^$/d' || true)
summary_count=0
if [ -n "$schemas" ]; then
    for schema in $schemas; do
        if [ "$schema" = "information_schema" ] || [ "$schema" = "sys" ]; then
            continue
        fi
        tables=$(docker exec trino trino --execute "SHOW TABLES FROM ${trino_catalog}.\"${schema}\"" 2>/dev/null | tr -d '"' | grep -v -E '^(WARNING|Table|table|--+|\([0-9]+ rows?\))$' | sed '/^$/d' || true)
        if [ -n "$tables" ]; then
            for table in $tables; do
                echo "  ${schema}.${table}"
                summary_count=$((summary_count + 1))
            done
        fi
    done
fi
if [ "$summary_count" -eq 0 ]; then
    echo "  (none)"
fi
echo ""
echo "MinIO buckets cleared:"
echo "  - hive/ (Parquet files)"
echo "  - staging/ (temporary CSVs)"
echo "  - processed/ (archived CSVs)"
echo ""
echo "You can now re-upload files to raw/ bucket for fresh ingestion."
