#!/bin/bash
# Reset DataHub datasets only (preserves policies, users, and settings)
# This uses DataHub's API to soft-delete entities instead of wiping the database

set -e  # Exit on error

echo "=========================================="
echo "RESET DATAHUB DATASETS (SOFT DELETE)"
echo "=========================================="
echo ""
echo "This will delete dataset metadata from DataHub:"
echo "  ✓ All datasets (Hive tables, etc.)"
echo "  ✓ All lineage information"
echo "  ✓ Dataset tags, ownership, and documentation"
echo ""
echo "This will PRESERVE:"
echo "  ✓ Access policies and permissions"
echo "  ✓ Users and groups"
echo "  ✓ Glossary terms and tags definitions"
echo "  ✓ Domains"
echo ""
echo "⚠️  This does NOT delete:"
echo "  - Actual Hive tables (they remain in Trino)"
echo "  - Files in MinIO buckets"
echo "  - PostgreSQL audit records"
echo ""
read -p "Are you sure? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Starting DataHub dataset cleanup..."
echo ""

# Determine DataHub compose file
COMPOSE_FILE="docker-compose.datahub.quickstart.yml"
if [ ! -f "$COMPOSE_FILE" ]; then
    COMPOSE_FILE="docker-compose.yml"
fi
COMPOSE_ARGS="-f $COMPOSE_FILE"

# Get GMS container name
GMS_CONTAINER=$(docker ps --format "{{.Names}}" | grep datahub-gms | head -1)

if [ -z "$GMS_CONTAINER" ]; then
    echo "❌ DataHub GMS container not found. Is DataHub running?"
    exit 1
fi

echo "Using DataHub GMS container: $GMS_CONTAINER"
echo ""

# Function to get all datasets
get_all_datasets() {
    docker exec "$GMS_CONTAINER" curl -s -X POST 'http://localhost:8080/api/graphql' \
        -H 'Content-Type: application/json' \
        --data-raw '{
            "query": "query { search(input: { type: DATASET, query: \"*\", start: 0, count: 1000 }) { total searchResults { entity { urn } } } }"
        }' 2>/dev/null
}

# Function to delete a dataset by URN
delete_dataset() {
    local urn=$1
    docker exec "$GMS_CONTAINER" curl -s -X POST 'http://localhost:8080/entities?action=delete' \
        -H 'Content-Type: application/json' \
        --data-raw "{\"urn\":\"$urn\"}" 2>/dev/null
}

# Step 1: Get all datasets
echo "1/4 Fetching all datasets from DataHub..."
datasets_response=$(get_all_datasets)

# Parse URNs using grep and sed (more portable than jq)
urns=$(echo "$datasets_response" | grep -o '"urn":"[^"]*"' | sed 's/"urn":"//' | sed 's/"$//' || echo "")
reported_total=$(echo "$datasets_response" | grep -o '"total":[0-9]*' | sed 's/"total"://' || echo "0")

if [ -z "$urns" ]; then
    echo "  ℹ️  No datasets found in DataHub"
    echo ""
    echo "=========================================="
    echo "NOTHING TO DELETE"
    echo "=========================================="
    exit 0
fi

# Count actual URNs received (more reliable than DataHub's "total" field)
actual_count=$(echo "$urns" | wc -l | tr -d ' ')

if [ "$reported_total" != "$actual_count" ]; then
    echo "  ℹ️  DataHub reports $reported_total datasets, but returning $actual_count URNs"
    echo "  ✓ Found $actual_count datasets to delete"
else
    echo "  ✓ Found $actual_count datasets to delete"
fi
total=$actual_count
echo ""

# Step 2: Delete each dataset
echo "2/4 Deleting datasets via DataHub API..."
count=0
for urn in $urns; do
    count=$((count + 1))
    echo "  [$count/$total] Deleting: $urn"
    delete_dataset "$urn"
    # Rate limiting to avoid overwhelming the API
    if [ $((count % 10)) -eq 0 ]; then
        sleep 1
    fi
done
echo "  ✓ Deleted $count datasets"
echo ""

# Step 3: Clear Elasticsearch index (for immediate UI refresh)
echo "3/4 Refreshing search index..."
ES_CONTAINER=$(docker ps --format "{{.Names}}" | grep elasticsearch | head -1)
if [ -n "$ES_CONTAINER" ]; then
    # Just refresh the index, don't delete it
    docker exec "$ES_CONTAINER" curl -s -X POST 'http://localhost:9200/datasetindex/_refresh' > /dev/null 2>&1 \
        && echo "  ✓ Search index refreshed" \
        || echo "  ⚠️  Index refresh failed (non-critical)"
else
    echo "  ⚠️  Elasticsearch container not found (skipping)"
fi
echo ""

# Step 4: Trigger DataHub reindex to sync
echo "4/4 Triggering DataHub reindex..."
response=$(docker exec "$GMS_CONTAINER" curl -s -X POST 'http://localhost:8080/operations?action=restoreIndices' 2>/dev/null || echo "")
if echo "$response" | grep -q "success\|true" 2>/dev/null; then
    echo "  ✓ Reindex triggered successfully"
else
    echo "  ⚠️  Reindex may not have completed (check DataHub logs if needed)"
fi

echo ""
echo "=========================================="
echo "DATASET CLEANUP COMPLETE"
echo "=========================================="
echo ""
echo "DataHub UI: http://localhost:9002"
echo ""
echo "✓ Deleted $count datasets"
echo "✓ Preserved all policies and permissions"
echo "✓ Preserved users and groups"
echo "✓ Preserved glossary terms and domains"
echo ""
echo "Next ingestion will create fresh dataset metadata."
echo ""
echo "Note: If datasets still appear in the UI:"
echo "  1. Clear browser cache (Ctrl+Shift+R or Cmd+Shift+R)"
echo "  2. Wait 1-2 minutes for search index to update"
echo "  3. If DataHub reported more datasets than were deleted,"
echo "     run this script again or use reset_datahub.sh for a deeper clean"
echo ""
