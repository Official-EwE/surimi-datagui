#!/bin/bash
# Reset ONLY the audit table (keep Hive tables and files)
# Useful when you want to reprocess files without deleting existing data

set -e  # Exit on error

echo "=========================================="
echo "RESET AUDIT TABLE ONLY"
echo "=========================================="
echo ""
echo "This will:"
echo "  - Clear all audit records in PostgreSQL"
echo ""
echo "This will NOT:"
echo "  - Delete Hive tables"
echo "  - Delete files from MinIO buckets"
echo ""
echo "Effect: Files will be reprocessed on next DAG run"
echo ""
read -p "Continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Clearing audit table..."

# Clear audit table
docker exec postgres psql -U postgres -d datahub -c "TRUNCATE ingestion_audit;"

echo ""
echo "=========================================="
echo "AUDIT TABLE CLEARED"
echo "=========================================="
echo ""
echo "Verification:"
docker exec postgres psql -U postgres -d datahub -c "SELECT COUNT(*) as remaining_records FROM ingestion_audit;"
echo ""
echo "Next DAG run will reprocess all files in raw/ bucket."
