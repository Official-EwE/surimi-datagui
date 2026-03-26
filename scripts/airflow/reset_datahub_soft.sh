#!/bin/bash
# Soft DataHub reset - only clears Elasticsearch index (fastest)
# Metadata still exists in Neo4j but won't appear in search/UI until reindexed

set -e  # Exit on error

echo "=========================================="
echo "SOFT DATAHUB RESET (Elasticsearch only)"
echo "=========================================="
echo ""
echo "This will:"
echo "  - Clear Elasticsearch search index"
echo "  - Hide datasets from DataHub UI temporarily"
echo ""
echo "This will NOT:"
echo "  - Delete lineage graph (Neo4j)"
echo "  - Delete event history (Kafka)"
echo ""
echo "Effect: Datasets disappear from UI but can be restored"
echo "        by re-running ingestion or reindexing"
echo ""
read -p "Continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Clearing Elasticsearch indices..."

# Get actual container name
ES_CONTAINER=$(docker ps --format "{{.Names}}" | grep elasticsearch | head -1)

if [ -n "$ES_CONTAINER" ]; then
    # Delete DataHub dataset indices
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/dataset*' 2>/dev/null
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/chart*' 2>/dev/null
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/dashboard*' 2>/dev/null
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/dataflow*' 2>/dev/null
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/datajob*' 2>/dev/null
    echo "  ✓ DataHub dataset indices cleared"
else
    echo "  ⚠️  Elasticsearch container not found"
fi

echo ""
echo "Restarting DataHub GMS to trigger reindex..."
GMS_CONTAINER=$(docker ps --format "{{.Names}}" | grep datahub-gms | head -1)
if [ -n "$GMS_CONTAINER" ]; then
    docker restart "$GMS_CONTAINER" 2>/dev/null && echo "  ✓ GMS restarted"
else
    echo "  ⚠️  GMS container not found"
fi

echo ""
echo "=========================================="
echo "SOFT RESET COMPLETE"
echo "=========================================="
echo ""
echo "Elasticsearch indices cleared."
echo "DataHub UI may be empty until reindex completes."
echo ""
echo "To restore metadata:"
echo "  1. Wait 2-3 minutes for automatic reindex, OR"
echo "  2. Re-run your ingestion DAG"
echo ""
echo "DataHub UI: http://localhost:9002"
