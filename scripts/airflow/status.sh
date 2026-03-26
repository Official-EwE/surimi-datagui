#!/bin/bash
# Show current status of the ingestion pipeline
# Displays: Audit records, Hive tables, MinIO buckets, recent DAG runs

echo "=========================================="
echo "SURIMI INGESTION PIPELINE STATUS"
echo "=========================================="
echo ""

# 1. Audit Table Summary
echo "1. AUDIT TABLE"
echo "----------------------------------------"
docker exec postgres psql -U postgres -d datahub -c "
SELECT
    COUNT(*) as total_files,
    COUNT(DISTINCT table_name) as unique_tables,
    SUM(rows_appended) as total_rows,
    COUNT(CASE WHEN status = 'success' THEN 1 END) as successful,
    COUNT(CASE WHEN status = 'failed' THEN 1 END) as failed
FROM ingestion_audit;
" 2>/dev/null || echo "Audit table not initialized"

echo ""

# 2. Recent Ingestions
echo "2. RECENT INGESTIONS (Last 5)"
echo "----------------------------------------"
docker exec postgres psql -U postgres -d datahub -c "
SELECT
    table_name,
    rows_appended,
    status,
    processed_at
FROM ingestion_audit
ORDER BY processed_at DESC
LIMIT 5;
" 2>/dev/null || echo "No records found"

echo ""

# 3. Hive Tables
echo "3. HIVE TABLES"
echo "----------------------------------------"
tables=$(docker exec trino trino --execute "SHOW TABLES FROM hive.default" 2>/dev/null | grep -v "WARNING" | tr -d '"' || echo "")
if [ -n "$tables" ]; then
    for table in $tables; do
        echo "Table: $table"
        # Get row count
        count=$(docker exec trino trino --execute "SELECT COUNT(*) FROM hive.default.$table" 2>/dev/null | grep -v "WARNING" | tail -1 | tr -d '"' || echo "N/A")
        echo "  Rows: $count"
    done
else
    echo "No tables found"
fi

echo ""

# 4. MinIO Buckets
echo "4. MINIO BUCKETS"
echo "----------------------------------------"
echo "Raw bucket:"
raw_count=$(docker exec minio sh -c "ls -d /bucket_data/data/raw/*/* 2>/dev/null | wc -l" || echo "0")
echo "  Folders: $raw_count"

echo ""
echo "Staging bucket:"
staging_count=$(docker exec minio sh -c "ls -d /bucket_data/data/staging/*/* 2>/dev/null | wc -l" || echo "0")
echo "  Folders: $staging_count"

echo ""
echo "Hive storage:"
hive_tables=$(docker exec minio sh -c "ls -d /bucket_data/data/hive/*/* 2>/dev/null | wc -l" || echo "0")
echo "  Tables: $hive_tables"

echo ""
echo "Processed bucket:"
processed_count=$(docker exec minio sh -c "ls -d /bucket_data/data/processed/*/* 2>/dev/null | wc -l" || echo "0")
echo "  Folders: $processed_count"

echo ""

# 5. Airflow DAG Status
echo "5. AIRFLOW DAG STATUS"
echo "----------------------------------------"
dag_state=$(docker exec airflow-scheduler airflow dags list 2>/dev/null | grep comprehensive_csv_ingestion || echo "DAG not found")
echo "$dag_state"

echo ""
echo "=========================================="
echo "END OF STATUS REPORT"
echo "=========================================="
