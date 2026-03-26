#!/bin/bash
# Reset DataHub metadata completely
# This clears all datasets, lineage, and metadata from DataHub

set -e  # Exit on error

echo "=========================================="
echo "RESET DATAHUB METADATA"
echo "=========================================="
echo ""
echo "This will delete ALL metadata from DataHub:"
echo "  - All datasets (Hive tables, etc.)"
echo "  - All lineage information"
echo "  - All tags, glossary terms, ownership"
echo "  - Search indexes"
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
echo "Starting DataHub metadata reset..."
echo ""

# Determine DataHub compose file (root-level)
COMPOSE_FILE="docker-compose.datahub.quickstart.yml"
if [ ! -f "$COMPOSE_FILE" ]; then
    COMPOSE_FILE="docker-compose.yml"
fi
COMPOSE_ARGS="-f $COMPOSE_FILE"

# Get actual container names (handle project prefix)
ES_CONTAINER=$(docker ps --format "{{.Names}}" | grep elasticsearch | head -1)
NEO4J_CONTAINER=$(docker ps --format "{{.Names}}" | grep neo4j | head -1)
KAFKA_CONTAINER=$(docker ps --format "{{.Names}}" | grep -E "broker|kafka" | head -1)
MYSQL_CONTAINER=$(docker ps --format "{{.Names}}" | grep -E "mysql" | grep -v "mysql-setup" | head -1)

# Method 1: Clear Elasticsearch indices (search index)
echo "1/7 Clearing Elasticsearch indices..."
if [ -n "$ES_CONTAINER" ]; then
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/datahub*' 2>/dev/null
    docker exec "$ES_CONTAINER" curl -s -X DELETE 'http://localhost:9200/.datahub*' 2>/dev/null
    echo "  ✓ Elasticsearch indices cleared"
else
    echo "  ⚠️  Elasticsearch container not found"
fi

# Method 2: Clear Neo4j graph database (lineage)
echo "2/7 Clearing Neo4j graph database..."
if [ -n "$NEO4J_CONTAINER" ]; then
    docker exec "$NEO4J_CONTAINER" cypher-shell -u neo4j -p datahub "MATCH (n) DETACH DELETE n" 2>/dev/null && echo "  ✓ Neo4j graph cleared" || echo "  ⚠️  Neo4j authentication failed (may use different password)"
else
    echo "  ⚠️  Neo4j container not found"
fi

# Method 3: Clear MySQL metadata tables (PRESERVE policies and users)
echo "3/7 Clearing MySQL metadata tables (preserving policies)..."
if [ -n "$MYSQL_CONTAINER" ]; then
    # Only clear entity-specific tables, preserve policy/user tables
    docker exec "$MYSQL_CONTAINER" mysql -u root -pdatahub datahub -e "
        -- Disable foreign key checks
        SET FOREIGN_KEY_CHECKS=0;

        -- Clear entity metadata (datasets, charts, dashboards, etc.)
        TRUNCATE TABLE metadata_aspect_v2;
        TRUNCATE TABLE metadata_index;

        -- Clear entity-specific tables but preserve policies and users
        DELETE FROM metadata_aspect WHERE urn LIKE 'urn:li:dataset:%';
        DELETE FROM metadata_aspect WHERE urn LIKE 'urn:li:chart:%';
        DELETE FROM metadata_aspect WHERE urn LIKE 'urn:li:dashboard:%';
        DELETE FROM metadata_aspect WHERE urn LIKE 'urn:li:dataFlow:%';
        DELETE FROM metadata_aspect WHERE urn LIKE 'urn:li:dataJob:%';

        -- Re-enable foreign key checks
        SET FOREIGN_KEY_CHECKS=1;
    " 2>/dev/null \
        && echo "  ✓ MySQL entity metadata cleared (policies preserved)" \
        || echo "  ⚠️  MySQL selective clear failed - falling back to full reset"

    # Fallback: If selective clear failed, do full reset and restore policies later
    if [ $? -ne 0 ]; then
        echo "  Attempting full database reset..."
        docker exec "$MYSQL_CONTAINER" mysql -u root -pdatahub -e "DROP DATABASE IF EXISTS datahub; CREATE DATABASE datahub;" 2>/dev/null \
            && echo "  ✓ MySQL datahub database reset (policies will be restored)" \
            || echo "  ⚠️  MySQL reset failed (root password may differ)"

        # Recreate MySQL schema via setup/upgrade container
        echo "  Reinitializing MySQL schema..."
        docker-compose $COMPOSE_ARGS up -d mysql-setup 2>/dev/null \
            && echo "  ✓ MySQL schema initialized (mysql-setup)" \
            || echo "  ⚠️  mysql-setup not available in compose file"
    fi
else
    echo "  ⚠️  MySQL container not found"
fi

# Method 4: Clear Kafka topics (optional - event stream)
echo "4/7 Clearing Kafka topics..."
if [ -n "$KAFKA_CONTAINER" ]; then
    topics=$(docker exec "$KAFKA_CONTAINER" kafka-topics --bootstrap-server localhost:9092 --list 2>/dev/null | grep -E "MetadataChangeLog|MetadataAuditEvent|FailedMetadataChangeEvent" || echo "")
    if [ -n "$topics" ]; then
        for topic in $topics; do
            docker exec "$KAFKA_CONTAINER" kafka-topics --bootstrap-server localhost:9092 --delete --topic "$topic" 2>/dev/null && echo "  Deleted topic: $topic" || echo "  Failed to delete: $topic"
        done
    else
        echo "  No DataHub Kafka topics found (normal if not used)"
    fi
else
    echo "  ⚠️  Kafka container not found"
fi

# Method 5: Restart DataHub services to reinitialize (include upgrade)
echo "5/8 Restarting DataHub services..."
docker-compose $COMPOSE_ARGS up -d datahub-upgrade 2>/dev/null \
    && echo "  ✓ DataHub upgrade service started" \
    || echo "  ⚠️  Upgrade service start failed"
docker-compose $COMPOSE_ARGS up -d datahub-gms datahub-frontend-react datahub-actions 2>/dev/null \
    && echo "  ✓ DataHub services started" \
    || echo "  ⚠️  DataHub services start failed"

echo ""
echo "Waiting for DataHub to reinitialize (30 seconds)..."
sleep 30

# Method 6: Trigger reindex to sync search with storage
echo "6/8 Triggering DataHub reindex..."
reindex_success="false"
reindex_endpoints=(
    "http://localhost:8080/operations?action=restoreIndices"
    "http://localhost:8080/operations?action=reindex"
)
for endpoint in "${reindex_endpoints[@]}"; do
    response=$(docker-compose $COMPOSE_ARGS exec -T datahub-gms sh -c "curl -s -X POST '$endpoint' -w 'HTTPSTATUS:%{http_code}'" 2>/dev/null || true)
    body="${response%HTTPSTATUS:*}"
    status="${response##*HTTPSTATUS:}"
    if [ -n "$status" ] && [ "$status" -ge 200 ] && [ "$status" -lt 300 ]; then
        echo "  ✓ Reindex requested via ${endpoint}"
        reindex_success="true"
        break
    fi
    if [ -n "$status" ]; then
        echo "  ⚠️  Reindex endpoint failed (${status}): ${endpoint}"
    else
        echo "  ⚠️  Reindex endpoint failed: ${endpoint}"
    fi
    if [ -n "$body" ]; then
        echo "     Response: $body"
    fi
done
if [ "$reindex_success" != "true" ]; then
    echo "  ⚠️  Reindex request failed for all endpoints"
fi

# Method 7: Restore default access policies (if needed after full reset)
echo "7/8 Checking and restoring access policies if needed..."
# Only restore if policies are missing (happens after full DB reset fallback)
policy_count=$(docker-compose $COMPOSE_ARGS exec -T datahub-gms curl -s -X POST 'http://localhost:8080/api/graphql' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"query { listPolicies(input: { start: 0, count: 1 }) { total } }"}' 2>/dev/null | grep -o '"total":[0-9]*' | grep -o '[0-9]*' || echo "0")

if [ "$policy_count" = "0" ]; then
    echo "  No policies found, restoring defaults..."
else
    echo "  ✓ Policies already exist ($policy_count found), skipping restoration"
    echo ""
    echo "=========================================="
    echo "DATAHUB RESET COMPLETE"
    echo "=========================================="
    echo ""
    echo "DataHub UI: http://localhost:9002"
    echo "Login: datahub / datahub"
    echo ""
    echo "All dataset metadata has been cleared."
    echo "Access policies have been preserved."
    echo "Next ingestion will create fresh metadata."
    echo ""
    echo "Note: If datasets still appear, you may need to:"
    echo "  1. Clear browser cache"
    echo "  2. Wait 1-2 minutes for reindexing"
    echo "  3. Run: docker-compose restart elasticsearch"
    exit 0
fi

# Method 8: Restore default access policies
echo "8/8 Restoring default access policies..."
echo "  Creating 'All Users - View All Resources' policy..."
docker-compose $COMPOSE_ARGS exec -T datahub-gms curl -s -X POST 'http://localhost:8080/api/graphql' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"mutation { createPolicy(input: { type: METADATA, name: \"All Users - View All Resources\", description: \"Allows all users to view all metadata entities\", state: ACTIVE, resources: { allResources: true }, privileges: [\"VIEW_ENTITY_PAGE\"], actors: { allUsers: true, resourceOwners: false, allGroups: false } }) }"}' \
  > /dev/null 2>&1 && echo "  ✓ View policy created" || echo "  ⚠️  Failed to create view policy"

echo "  Creating 'All Users - Edit Entity' policy..."
docker-compose $COMPOSE_ARGS exec -T datahub-gms curl -s -X POST 'http://localhost:8080/api/graphql' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"mutation { createPolicy(input: { type: METADATA, name: \"All Users - Edit Entity\", description: \"Allows all users to edit documentation, tags, terms, and ownership on all entities\", state: ACTIVE, resources: { allResources: true }, privileges: [\"EDIT_ENTITY_TAGS\", \"EDIT_ENTITY_GLOSSARY_TERMS\", \"EDIT_ENTITY_OWNERS\", \"EDIT_ENTITY_DOCS\", \"EDIT_ENTITY\"], actors: { allUsers: true, resourceOwners: false, allGroups: false } }) }"}' \
  > /dev/null 2>&1 && echo "  ✓ Edit policy created" || echo "  ⚠️  Failed to create edit policy"

echo "  Creating 'All Users - Manage Domains' policy..."
docker-compose $COMPOSE_ARGS exec -T datahub-gms curl -s -X POST 'http://localhost:8080/api/graphql' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"mutation { createPolicy(input: { type: METADATA, name: \"All Users - Manage Domains\", description: \"Allows all users to create and manage domains\", state: ACTIVE, resources: { allResources: true }, privileges: [\"EDIT_ENTITY_DOMAINS\", \"CREATE_DOMAIN\"], actors: { allUsers: true, resourceOwners: false, allGroups: false } }) }"}' \
  > /dev/null 2>&1 && echo "  ✓ Domain policy created" || echo "  ⚠️  Failed to create domain policy"

echo "  Creating 'DataHub Admin - Platform Privileges' policy..."
docker-compose $COMPOSE_ARGS exec -T datahub-gms curl -s -X POST 'http://localhost:8080/api/graphql' \
  -H 'Content-Type: application/json' \
  --data-raw '{"query":"mutation { createPolicy(input: { type: PLATFORM, name: \"DataHub Admin - Platform Privileges\", description: \"Grants admin users full platform privileges\", state: ACTIVE, privileges: [\"MANAGE_POLICIES\", \"MANAGE_USERS_AND_GROUPS\", \"MANAGE_INGESTION\", \"MANAGE_SECRETS\", \"MANAGE_GLOSSARIES\", \"MANAGE_TAGS\", \"MANAGE_DOMAINS\", \"GENERATE_PERSONAL_ACCESS_TOKENS\", \"VIEW_ANALYTICS\"], actors: { users: [\"urn:li:corpuser:datahub\"], resourceOwners: false, allUsers: false, allGroups: false } }) }"}' \
  > /dev/null 2>&1 && echo "  ✓ Admin policy created" || echo "  ⚠️  Failed to create admin policy"

echo ""
echo "=========================================="
echo "DATAHUB RESET COMPLETE"
echo "=========================================="
echo ""
echo "DataHub UI: http://localhost:9002"
echo "Login: datahub / datahub"
echo ""
echo "All metadata has been cleared."
echo "Default access policies have been restored."
echo "Next ingestion will create fresh metadata."
echo ""
echo "Note: If datasets still appear, you may need to:"
echo "  1. Clear browser cache"
echo "  2. Wait 1-2 minutes for reindexing"
echo "  3. Run: docker-compose restart elasticsearch"
