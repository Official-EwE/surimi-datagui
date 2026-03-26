# Superset with Trino Auto-Configuration

This document describes the automatic Trino database connection setup for Apache Superset in the SURIMI DataLab platform.

## Overview

Superset is now configured to automatically initialize with a Trino database connection on first startup. This eliminates the need for manual database connection setup.

## What Was Added

### 1. Configuration Files

The following files were added to the `superset/` directory:

#### `superset/superset_config.py`
- Custom Superset configuration file
- Sets up database connection and security settings
- Configures SQLAlchemy connection to PostgreSQL metadata database

#### `superset/init_trino.py`
- Python script that runs after Superset initialization
- Automatically adds Trino database connection to Superset
- Checks if connection already exists to prevent duplicates
- Creates connection with proper settings:
  - Database name: "Trino (Hive Catalog)"
  - URI: `trino://admin@trino:8080/hive/default`
  - SQL Lab enabled
  - Async queries enabled
  - DML operations allowed

#### `superset/docker-entrypoint.sh`
- Custom entrypoint script that orchestrates initialization
- Steps performed:
  1. Create admin user (username: `admin`, password: `admin`)
  2. Upgrade database schema
  3. Initialize Superset
  4. Run Trino connection initialization script
  5. Start Superset web server

#### `superset/README.md`
- Comprehensive documentation for Superset configuration
- Usage instructions
- Troubleshooting guide
- Security notes

#### `superset/test_trino_connection.sh`
- Bash script to verify Trino connection setup
- Checks container health
- Validates connection creation
- Provides next steps

### 2. Docker Configuration Changes

#### `superset/Dockerfile`
Updated to:
- Install Trino and SQLAlchemy-Trino drivers
- Copy configuration files to appropriate locations
- Set environment variable for custom config
- Use custom entrypoint script
- Set proper file permissions

#### `docker-compose.yml`
Updated Superset service to:
- Remove inline command (now using custom entrypoint)
- Add `start_period: 60s` to health check to allow for initialization
- Maintain dependencies on PostgreSQL and Trino services

## How It Works

### Initialization Flow

```
Container Start
    ↓
docker-entrypoint.sh runs
    ↓
1. Create admin user (admin/admin)
    ↓
2. superset db upgrade (PostgreSQL schema)
    ↓
3. superset init (load examples, etc.)
    ↓
4. init_trino.py runs
    ├─ Wait for Superset DB to be ready
    ├─ Check if "Trino (Hive Catalog)" exists
    ├─ If not exists: Create database connection
    └─ Log results
    ↓
5. Start Superset web server (port 8088)
```

### Trino Connection Details

The auto-created connection has these properties:

```python
Database(
    database_name="Trino (Hive Catalog)",
    sqlalchemy_uri="trino://admin@trino:8080/hive/default",
    expose_in_sqllab=True,      # Available in SQL Lab
    allow_run_async=True,        # Async query execution
    allow_dml=True,              # INSERT, UPDATE, DELETE allowed
    allow_file_upload=False,     # No CSV uploads to Trino
    extra='{"allows_virtual_table_explore": true}'
)
```

## Usage

### Starting Superset

```bash
# Build the updated Superset image
docker-compose build superset

# Start Superset
docker-compose up -d superset

# Watch initialization logs
docker-compose logs -f superset
```

### Testing the Setup

```bash
# Run the test script
./superset/test_trino_connection.sh

# Or manually test
docker exec -it superset python /app/docker/init_trino.py
```

### Accessing Superset

1. Navigate to http://localhost:8088
2. Login with:
   - Username: `admin`
   - Password: `admin`

### Using Trino in SQL Lab

1. Click **SQL Lab** → **SQL Editor** in the top menu
2. In the database dropdown, select **Trino (Hive Catalog)**
3. In the schema dropdown, select **default**
4. Write and execute queries:

```sql
-- List all tables
SHOW TABLES FROM hive.default;

-- Query a table
SELECT * FROM hive.default.your_table_name LIMIT 100;

-- Show table structure
DESCRIBE hive.default.your_table_name;

-- Join multiple tables
SELECT
    a.column1,
    b.column2
FROM hive.default.table_a a
JOIN hive.default.table_b b ON a.id = b.id
LIMIT 10;
```

### Creating Datasets and Charts

1. Go to **Data** → **Datasets**
2. Click **+ Dataset** button
3. Select:
   - **Database**: Trino (Hive Catalog)
   - **Schema**: default
   - **Table**: (choose from dropdown)
4. Click **Create Dataset and Create Chart**
5. Choose a visualization type
6. Configure your chart and save

## Verifying the Setup

### Check Trino Connection in Superset UI

1. Go to **Settings** → **Database Connections**
2. Look for "Trino (Hive Catalog)" in the list
3. Click the database name to see details
4. Click **Test Connection** button
5. Should see: "Connection looks good!"

### Check from Command Line

```bash
# Check if connection exists in database
docker exec -it postgres psql -U postgres -d superset -c \
  "SELECT database_name, sqlalchemy_uri FROM dbs WHERE database_name LIKE '%Trino%';"

# Test connection from Superset container
docker exec -it superset python << EOF
from superset.models.core import Database
db = Database.query.filter_by(database_name="Trino (Hive Catalog)").first()
print(f"Database found: {db.database_name if db else 'None'}")
print(f"URI: {db.sqlalchemy_uri if db else 'N/A'}")
EOF
```

### Verify Trino Can Be Queried

```bash
# Test from Trino directly
docker exec -it trino trino --execute "SHOW CATALOGS;"
docker exec -it trino trino --execute "SHOW SCHEMAS FROM hive;"
docker exec -it trino trino --execute "SHOW TABLES FROM hive.default;"
```

## Troubleshooting

### Connection Not Auto-Created

If the Trino connection wasn't created automatically:

1. Check Superset logs:
   ```bash
   docker-compose logs superset | grep -i trino
   ```

2. Manually run initialization:
   ```bash
   docker exec -it superset python /app/docker/init_trino.py
   ```

3. If still failing, create manually:
   - Go to Settings → Database Connections → + Database
   - Select Trino
   - Enter URI: `trino://admin@trino:8080/hive/default`
   - Test and save

### "Connection Refused" Error

If you see connection refused errors:

1. Verify Trino is running and healthy:
   ```bash
   docker-compose ps trino
   docker exec -it trino trino --execute "SELECT 1"
   ```

2. Check network connectivity:
   ```bash
   docker exec -it superset ping -c 3 trino
   docker exec -it superset curl http://trino:8080/ui/
   ```

3. Verify Trino port in docker-compose.yml (should be 8080)

### "No catalog named 'hive'" Error

If Trino can't find the hive catalog:

1. Check Trino catalog configuration:
   ```bash
   docker exec -it trino cat /etc/trino/catalog/hive.properties
   ```

2. Verify Hive Metastore is running:
   ```bash
   docker-compose ps hive-metastore
   docker-compose logs hive-metastore | tail -20
   ```

3. Check Trino can connect to Hive Metastore:
   ```bash
   docker exec -it trino trino --execute "SHOW CATALOGS;"
   ```

### Re-initialize Everything

To completely reset and re-initialize:

```bash
# Stop containers
docker-compose stop superset postgres

# Remove Superset volume (WARNING: deletes all dashboards!)
docker volume rm datagui_claude_version_superset_data

# Restart
docker-compose up -d superset

# Watch logs
docker-compose logs -f superset
```

## Security Considerations

### Development vs Production

The current setup is configured for **development use only**:

- ✗ Default admin credentials (admin/admin)
- ✗ Simple secret key
- ✗ No authentication beyond basic login
- ✗ No TLS/HTTPS
- ✗ Wide permissions (DML allowed)

### Production Recommendations

Before deploying to production:

1. **Change Admin Credentials**
   ```bash
   docker exec -it superset superset fab reset-password \
     --username admin --password <strong-password>
   ```

2. **Set Strong Secret Key**
   ```bash
   # In docker-compose.yml or .env file
   SUPERSET_SECRET_KEY=$(openssl rand -base64 42)
   ```

3. **Configure Authentication**
   - Set up LDAP, OAuth, or SAML in superset_config.py
   - See: https://superset.apache.org/docs/configuration/configuring-superset

4. **Restrict Permissions**
   - Create role-based access controls
   - Limit SQL Lab access
   - Disable DML for read-only users

5. **Enable TLS**
   - Configure HTTPS in reverse proxy (nginx/traefik)
   - Update connection URIs to use SSL

6. **Review Connection Settings**
   - Consider disabling `allow_dml` for production
   - Restrict schemas/tables that can be accessed
   - Set query timeouts

See `DEPLOYMENT_CHECKLIST.md` for full production deployment guide.

## Integration with SURIMI Data Flow

The Superset → Trino integration fits into the overall data flow:

```
CSV Files
    ↓
MinIO (/raw/)
    ↓
Ingestion Service (validation, schema detection)
    ↓
MinIO (/staging/ as Parquet)
    ↓
Hive Metastore (table metadata)
    ↓
Trino (SQL query engine)
    ↓
╔══════════════════════════════╗
║  SUPERSET (BI & Analytics)   ║  ← YOU ARE HERE
║  - SQL Lab for ad-hoc queries║
║  - Datasets for modeling     ║
║  - Charts & Dashboards       ║
╚══════════════════════════════╝
```

### Typical Workflow

1. **Data Engineer**: Uploads CSV files to MinIO `/raw/`
2. **Ingestion Service**: Processes CSV → Parquet, registers in Hive Metastore
3. **Data Analyst**: Uses Superset SQL Lab to query tables via Trino
4. **Data Analyst**: Creates datasets from validated tables
5. **Business User**: Views dashboards and visualizations

## File Reference

### Created Files

```
superset/
├── Dockerfile                    # Custom image with Trino driver
├── superset_config.py           # Superset configuration
├── init_trino.py                # Auto-add Trino connection
├── docker-entrypoint.sh         # Custom initialization script
├── test_trino_connection.sh     # Verification script
└── README.md                    # Usage documentation
```

### Modified Files

```
docker-compose.yml               # Updated Superset service definition
```

## Next Steps

1. **Build and Start**
   ```bash
   docker-compose build superset
   docker-compose up -d superset
   ```

2. **Verify Setup**
   ```bash
   ./superset/test_trino_connection.sh
   ```

3. **Login and Explore**
   - Open http://localhost:8088
   - Login: admin / admin
   - Navigate to SQL Lab

4. **Create Your First Visualization**
   - Query a table in SQL Lab
   - Save results as a dataset
   - Create a chart
   - Add to a dashboard

5. **Review Security**
   - Change admin password
   - Configure proper authentication
   - Set up user roles

## Additional Resources

- **Superset Documentation**: https://superset.apache.org/docs/intro
- **Trino Documentation**: https://trino.io/docs/current/
- **SQLAlchemy-Trino**: https://github.com/trinodb/sqlalchemy-trino
- **SURIMI Architecture Guide**: `ARCHITECTURE_GUIDE.md`
- **Deployment Checklist**: `DEPLOYMENT_CHECKLIST.md`

## Support

For issues or questions:

1. Check logs: `docker-compose logs superset`
2. Run test script: `./superset/test_trino_connection.sh`
3. Review `superset/README.md`
4. Check Trino connectivity: `docker exec -it trino trino`
5. Verify Hive Metastore: `docker-compose logs hive-metastore`

---

**Last Updated**: 2025-12-09
**SURIMI DataLab Version**: 1.0
**Superset Version**: Latest (apache/superset:latest)
**Trino Driver**: sqlalchemy-trino
