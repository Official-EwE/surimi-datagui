# Superset Quick Reference

## Quick Start

```bash
# Build and start
docker-compose build superset
docker-compose up -d superset

# Watch logs
docker-compose logs -f superset

# Test connection
./superset/test_trino_connection.sh
```

## Access

- **URL**: http://localhost:8088
- **Username**: admin
- **Password**: admin

## Trino Connection

- **Name**: Trino (Hive Catalog)
- **URI**: trino://admin@trino:8080/hive/default
- **Catalog**: hive
- **Schema**: default

## Common SQL Lab Queries

```sql
-- Show all tables
SHOW TABLES FROM hive.tables;

-- Describe table
DESCRIBE hive.tables.table_name;

-- Query table
SELECT * FROM hive.tables.table_name LIMIT 100;

-- Show catalogs
SHOW CATALOGS;

-- Show schemas
SHOW SCHEMAS FROM hive;
```

## Common Tasks

### Create Dataset
1. Data → Datasets → + Dataset
2. Select: Trino (Hive Catalog) / default / table_name
3. Create Dataset and Create Chart

### Create Dashboard
1. Dashboards → + Dashboard
2. Add charts from existing datasets
3. Save

### SQL Lab Query
1. SQL Lab → SQL Editor
2. Select: Trino (Hive Catalog)
3. Select schema: default
4. Write query → Run

## Troubleshooting

```bash
# Check Superset status
docker-compose ps superset

# View logs
docker-compose logs superset | tail -50

# Test Trino connectivity
docker exec -it superset curl http://trino:8080/ui/

# Re-run initialization
docker exec -it superset python /app/docker/init_trino.py

# Reset Superset (WARNING: deletes everything!)
docker-compose stop superset
docker volume rm datagui_claude_version_superset_data
docker-compose up -d superset
```

## Files Location

- Config: `/app/docker/pythonpath_dev/superset_config.py`
- Init script: `/app/docker/init_trino.py`
- Entrypoint: `/app/docker/docker-entrypoint.sh`

## Security (CHANGE FOR PRODUCTION!)

```bash
# Change admin password
docker exec -it superset superset fab reset-password \
  --username admin --password <new-password>

# Generate secret key
openssl rand -base64 42
# Add to docker-compose.yml: SUPERSET_SECRET_KEY=<generated-key>
```

## Documentation

- Full setup guide: `SUPERSET_TRINO_SETUP.md`
- Usage guide: `superset/README.md`
- Architecture: `ARCHITECTURE_GUIDE.md`
- CLAUDE.md: Project overview for AI assistant
