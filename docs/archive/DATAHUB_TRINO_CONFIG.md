# DataHub Trino Connection Configuration

## Problem Solved
DataHub services are now connected to the same network as Trino, allowing them to communicate.

## Network Configuration
- **Unified Network**: `surimi-network` (all services including DataHub, Trino, MinIO, PostgreSQL, Hive Metastore, etc.)
- **Solution**: All services now run on a single shared network for simplified networking and communication

## Trino Connection Details for DataHub

When creating a Trino data source in DataHub UI, use these settings:

### Basic Configuration
- **Host**: `trino` (container name)
- **Port**: `8080`
- **Catalog**: `hive` (or whichever catalog you want to ingest)
- **Schema**: `default` (or specific schema)
- **Username**: `admin` (Trino default user)

### Connection URL Format
```
trino://trino:8080/hive
```

Or for specific schema:
```
trino://trino:8080/hive/default
```

### Authentication
- Trino in this setup runs without authentication by default
- If prompted for credentials, use:
  - Username: `admin`
  - Password: (leave empty)

## Verification Commands

To verify the connection from DataHub to Trino:

```bash
# Check networks datahub-gms is connected to
docker inspect datagui_claude_version-datahub-gms-1 --format '{{range $key, $value := .NetworkSettings.Networks}}{{$key}} {{end}}'

# Test connectivity
docker exec datagui_claude_version-datahub-gms-1 sh -c 'nc -zv trino 8080'

# Test Trino API
docker exec datagui_claude_version-datahub-gms-1 curl -s http://trino:8080/v1/info
```

## Creating Trino Source in DataHub UI

1. Log in to DataHub at http://localhost:9002
2. Navigate to **Ingestion** → **Sources**
3. Click **Create new source**
4. Select **Trino** as the source type
5. Fill in the configuration:
   ```yaml
   host_port: trino:8080
   catalog: hive
   schema_pattern:
     allow:
       - "default"
   username: admin
   ```
6. Save and run the ingestion

## Alternative: CLI-Based Ingestion

You can also create a recipe file and run ingestion via CLI:

### Recipe File (`trino_ingestion_recipe.yml`)
```yaml
source:
  type: trino
  config:
    host_port: "trino:8080"
    catalog: "hive"
    username: "admin"
    schema_pattern:
      allow:
        - "default"
    table_pattern:
      allow:
        - "*"

sink:
  type: datahub-rest
  config:
    server: "http://datahub-gms:8080"
```

### Run Ingestion
```bash
# Install DataHub CLI if not already installed
pip3 install --user acryldata-datahub

# Set environment variables
export PATH="$PATH:$HOME/Library/Python/3.9/bin"
export DATAHUB_GMS_URL=http://localhost:8090

# Check connection
datahub check gms

# Run ingestion
datahub ingest deploy -c trino_ingestion_recipe.yml
```

## Troubleshooting

### If connection still fails:
1. Verify both services are running:
   ```bash
   docker ps | grep -E "trino|datahub-gms"
   ```

2. Check Trino is accessible:
   ```bash
   curl http://localhost:8080/ui/
   ```

3. Check DataHub GMS logs:
   ```bash
   docker-compose -f docker-compose.datahub.quickstart.yml logs datahub-gms | tail -50
   ```

4. Ensure network exists:
   ```bash
   docker network ls | grep surimi-network
   ```

### If you need to reset:
```bash
# Restart DataHub services
docker-compose -f docker-compose.datahub.quickstart.yml restart

# Or fully recreate
docker-compose -f docker-compose.datahub.quickstart.yml down
docker-compose -f docker-compose.datahub.quickstart.yml up -d
```

## Files Modified
- `.env`:
  - Added `COMPOSE_PROJECT_NAME=surimi-datagui` to set a clean project name
- `docker-compose.yml`:
  - Renamed network from `data-network` to `surimi-network` for better clarity
  - Updated all service network references
  - Project name set via .env file
- `docker-compose.datahub.quickstart.yml`:
  - Added `name: surimi-datagui` at the top level to set project name
  - Changed default network to use external `surimi-network` (full name: `surimi-datagui_surimi-network`)
  - Removed separate `datahub_network` - all services now use unified network
  - Removed explicit network configuration from services (they all use the default network)

## Additional Notes
- **Project Name**: `surimi-datagui` - all containers use this prefix instead of the default directory-based name
- **Network**: All services share `surimi-datagui_surimi-network`
- This simplifies networking - no need to configure multiple networks or bridge connections
- DNS resolution works automatically: all services can reach each other by container name
- Container names follow pattern: `surimi-datagui-{service}-{number}`
- This configuration persists across container restarts
- If you add more services to either compose file, they will automatically join `surimi-network`
