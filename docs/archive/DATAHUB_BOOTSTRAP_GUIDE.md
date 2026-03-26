# DataHub Bootstrap Guide

## Issue
DataHub frontend shows a minimal UI with browse errors:
```
Exception while fetching data (/browse) : java.lang.RuntimeException: Failed to execute browse
```

## Root Cause
DataHub requires initialization/bootstrap to:
1. Create Elasticsearch indices for metadata
2. Initialize Neo4j graph database schema
3. Set up Kafka topics
4. Create default users and policies

## Current Status
- DataHub GMS (backend): ✅ Healthy (http://localhost:8090)
- DataHub Frontend: ✅ Running (http://localhost:3000)
- Elasticsearch: ✅ Healthy but **NO indices created**
- Neo4j: ✅ Healthy
- Kafka: ⚠️ Connection issues (GMS trying to connect to localhost:9092)

## Solutions

### Option 1: Use DataHub Quickstart (Recommended)

Stop current DataHub services and use the official quickstart:

```bash
# Stop current DataHub services
docker-compose stop datahub-gms datahub-frontend

# Clone DataHub repo and use their docker-compose
git clone https://github.com/datahub-project/datahub.git /tmp/datahub
cd /tmp/datahub/docker/quickstart
./quickstart.sh

# This will:
# - Start all required services
# - Bootstrap the system automatically
# - Create sample data
```

### Option 2: Manual Bootstrap with DataHub Upgrade Container

Run the bootstrap command explicitly:

```bash
docker run --rm \
  --network datagui_claude_version_data-network \
  -e DATAHUB_GMS_HOST=datahub-gms \
  -e DATAHUB_GMS_PORT=8080 \
  -e ELASTIC_CLIENT_HOST=elasticsearch \
  -e ELASTIC_CLIENT_PORT=9200 \
  -e NEO4J_HOST=bolt://neo4j:7687 \
  -e NEO4J_USERNAME=neo4j \
  -e NEO4J_PASSWORD=password \
  -e KAFKA_BOOTSTRAP_SERVER=kafka:29092 \
  acryldata/datahub-upgrade:latest \
  -u SystemUpdate
```

Wait for completion (may take 5-10 minutes), then refresh the DataHub UI.

### Option 3: Add DataHub System Update Init Container

Add an init container to docker-compose.yml that runs before GMS:

```yaml
  datahub-upgrade:
    image: acryldata/datahub-upgrade:latest
    container_name: datahub-upgrade
    command: -u SystemUpdate
    environment:
      DATAHUB_GMS_HOST: ${DATAHUB_GMS_HOST}
      DATAHUB_GMS_PORT: ${DATAHUB_GMS_PORT}
      ELASTIC_CLIENT_HOST: ${ES_HOST}
      ELASTIC_CLIENT_PORT: ${ES_PORT}
      NEO4J_HOST: bolt://${NEO4J_HOST}:${NEO4J_PORT}
      NEO4J_USERNAME: ${NEO4J_USERNAME}
      NEO4J_PASSWORD: ${NEO4J_PASSWORD}
      KAFKA_BOOTSTRAP_SERVER: ${KAFKA_BOOTSTRAP_SERVERS}
    depends_on:
      elasticsearch:
        condition: service_healthy
      neo4j:
        condition: service_healthy
      kafka:
        condition: service_started
      postgres:
        condition: service_healthy
      datahub-gms:
        condition: service_healthy
    networks:
      - data-network
    restart: "no"
```

Then run:
```bash
docker-compose up datahub-upgrade
```

### Option 4: Use DataHub CLI to Ingest Sample Data

Install DataHub CLI and ingest sample metadata:

```bash
# Install DataHub CLI
pip install acryl-datahub

# Configure connection
export DATAHUB_GMS_URL=http://localhost:8090

# Ingest sample data (this triggers initialization)
datahub docker ingest-sample-data

# Or manually create indices
datahub docker nuke  # WARNING: Resets everything
datahub docker bootstrap
```

## Verification

After bootstrap completes, verify:

```bash
# Check Elasticsearch indices
curl 'http://localhost:9200/_cat/indices?v' | grep datahub

# Should see indices like:
# - datasetindex_v2
# - corpuserindex_v2
# - dashboardindex_v2
# - etc.

# Check DataHub health
curl http://localhost:8090/health

# Test browse API
curl 'http://localhost:8090/api/v2/search?type=DATASET&input=*'
```

Then refresh DataHub UI at http://localhost:3000 - you should see the full interface.

## Expected Elasticsearch Indices

After successful bootstrap:
- `corpgroupindex_v2`
- `corpuserindex_v2`
- `dataflowindex_v2`
- `datajobindex_v2`
- `dataprocessindex_v2`
- `datasetindex_v2`
- `dashboardindex_v2`
- `chartindex_v2`
- `tagindex_v2`
- `mlmodelindex_v2`
- `mlfeatureindex_v2`
- `mlfeaturetableindex_v2`
- `mlprimarykeyindex_v2`
- `glossarytermindex_v2`
- `glossarynodeindex_v2`

## Troubleshooting

### Kafka Connection Issues
If you see "Bootstrap broker localhost:9092 disconnected":
- Ensure `KAFKA_BOOTSTRAP_SERVER` (singular) is set in GMS environment
- Check Kafka is accessible: `docker exec kafka kafka-topics --list --bootstrap-server localhost:9092`

### Elasticsearch Connection Issues
- Check ES is accessible: `curl http://localhost:9200`
- Verify ES_HOST and ES_PORT in GMS environment

### Neo4j Connection Issues
- Verify Neo4j credentials match in .env and GMS configuration
- Test connection: `docker exec neo4j cypher-shell -u neo4j -p password "RETURN 1"`

## Alternative: Use Managed DataHub

Consider using Acryl Data's managed DataHub Cloud:
- No bootstrap required
- Automatic updates
- Better performance
- Free tier available

Visit: https://acryldata.io/

## Next Steps

1. Choose one of the bootstrap options above
2. Run the bootstrap process
3. Verify Elasticsearch indices are created
4. Refresh DataHub UI
5. Login with datahub/datahub credentials
6. Start ingesting your actual metadata

## References

- Official DataHub Docs: https://datahubproject.io
- Quickstart Guide: https://datahubproject.io/docs/quickstart
- Bootstrap Command: https://datahubproject.io/docs/deploy/aws#bootstrap-datahub
