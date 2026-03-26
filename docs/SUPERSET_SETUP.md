# Apache Superset Setup and Configuration

This guide covers the complete setup, configuration, and usage of Apache Superset integrated with Trino for the SURIMI DataLab platform.

## Table of Contents

- [Overview](#overview)
- [Auto-Configuration](#auto-configuration)
- [Accessing Superset](#accessing-superset)
- [Using Trino Connection](#using-trino-connection)
- [Creating Visualizations](#creating-visualizations)
- [Troubleshooting](#troubleshooting)
- [Security Considerations](#security-considerations)

---

## Overview

Superset provides business intelligence and data visualization capabilities for SURIMI DataLab. It connects to Trino to query data stored in the lakehouse.

### What's Included

- Custom Dockerfile with Trino and SQLAlchemy drivers
- Automatic initialization and admin user creation
- Pre-configured Trino database connection
- Integration with the data flow pipeline

### Architecture Integration

```
CSV Files → MinIO → Ingestion → Parquet → Hive Metastore → Trino
                                                              ↓
                                                         SUPERSET
                                                    (BI & Dashboards)
```

---

## Auto-Configuration

### Automatic Setup

Superset is configured to automatically initialize on first startup:

**What happens automatically:**
1. Create admin user (username: `admin`, password: `admin`)
2. Upgrade database schema
3. Initialize Superset
4. Create Trino database connection
5. Start web server

### Configuration Files

The following files handle automatic configuration:

**`superset/Dockerfile`**
- Installs Trino drivers: `trino`, `sqlalchemy-trino`, `psycopg2-binary`
- Copies configuration files
- Sets up custom entrypoint

**`superset/superset_config.py`**
- Custom Superset configuration
- Database connection settings
- Security settings

**`superset/docker-entrypoint.sh`**
- Orchestrates initialization
- Creates admin user
- Adds Trino connection
- Starts web server

**`superset/init_trino.py`**
- Python script to add Trino connection
- Checks for existing connection
- Creates connection with proper settings

### Build and Start

```bash
# Build Superset image with Trino driver
docker-compose build superset

# Start Superset
docker-compose up -d superset

# Watch initialization logs
docker-compose logs -f superset
```

Wait 2-3 minutes for initialization to complete.

---

## Accessing Superset

### Login

1. Open http://localhost:8088 in your browser
2. Login credentials:
   - **Username**: `admin`
   - **Password**: `admin`

### Change Admin Password

**Recommended for production:**
```bash
docker exec -it superset superset fab reset-password \
  --username admin --password <new-strong-password>
```

---

## Using Trino Connection

### Verify Connection

The Trino connection is automatically created with these settings:

**Connection Details:**
- **Database Name**: "Trino (Hive Catalog)"
- **URI**: `trino://admin@trino:8080/hive/default`
- **SQL Lab**: Enabled
- **Async Queries**: Enabled
- **DML Operations**: Allowed

**To verify:**
1. Go to **Settings → Database Connections**
2. Find "Trino (Hive Catalog)" in the list
3. Click the database name
4. Click **Test Connection**
5. Should see: "Connection looks good!"

### Manual Connection (if needed)

If automatic connection fails, create manually:

1. Go to **Settings → Database Connections**
2. Click **+ Database**
3. Select **Trino** or **Other**
4. Enter:
   ```
   SQLAlchemy URI: trino://admin@trino:8080/hive/default
   ```
5. Click **Test Connection**
6. Click **Connect**

### Using SQL Lab

SQL Lab allows ad-hoc queries against Trino:

1. Click **SQL Lab → SQL Editor**
2. Select **Database**: "Trino (Hive Catalog)"
3. Select **Schema**: "default"
4. Write and execute queries:

```sql
-- List all tables
SHOW TABLES FROM hive.tables;

-- Query a table
SELECT * FROM hive.tables.your_table_name LIMIT 100;

-- Show table structure
DESCRIBE hive.tables.your_table_name;

-- Aggregate query
SELECT column1, COUNT(*) as count
FROM hive.tables.your_table_name
GROUP BY column1
ORDER BY count DESC
LIMIT 10;

-- Join multiple tables
SELECT
    a.column1,
    b.column2
FROM hive.tables.table_a a
JOIN hive.tables.table_b b ON a.id = b.id
LIMIT 10;
```

---

## Creating Visualizations

### Create a Dataset

Datasets are semantic layers on top of tables:

1. Go to **Data → Datasets**
2. Click **+ Dataset**
3. Select:
   - **Database**: Trino (Hive Catalog)
   - **Schema**: default
   - **Table**: (choose from dropdown)
4. Click **Create Dataset and Create Chart**

### Create a Chart

1. Select your dataset
2. Choose visualization type:
   - **Table**: Tabular data display
   - **Bar Chart**: Compare categories
   - **Line Chart**: Time series data
   - **Pie Chart**: Proportions
   - **Area Chart**: Stacked trends
   - **Scatter Plot**: Correlations
   - **Big Number**: Single metric
   - **And many more...**

3. Configure chart:
   - **Metrics**: Aggregations (COUNT, SUM, AVG, etc.)
   - **Dimensions**: Group by columns
   - **Filters**: WHERE conditions
   - **Time Range**: Date filtering

4. Click **Update Chart** to preview
5. Click **Save** to save the chart

### Example: Bar Chart

**Scenario**: Count of records by category

1. Dataset: `your_table_name`
2. Chart Type: **Bar Chart**
3. Configuration:
   - **Metrics**: `COUNT(*)`
   - **Dimensions**: `category_column`
   - **Sort by**: `COUNT(*)` DESC
   - **Limit**: 10

4. Click **Update Chart**
5. Save with meaningful name

### Example: Time Series

**Scenario**: Daily aggregation over time

1. Dataset: `your_table_name`
2. Chart Type: **Line Chart**
3. Configuration:
   - **Metrics**: `SUM(value_column)`
   - **Time Column**: `date_column`
   - **Time Grain**: Daily
   - **Time Range**: Last 30 days

4. Click **Update Chart**
5. Save chart

### Create a Dashboard

Dashboards combine multiple charts:

1. Go to **Dashboards**
2. Click **+ Dashboard**
3. Give it a name
4. Click **+ Add Chart** or **Drag** existing charts
5. Arrange charts in grid layout
6. Add **Text**, **Markdown**, or **Dividers** as needed
7. Click **Save**

### Dashboard Features

- **Filters**: Add dashboard-level filters
- **Auto-refresh**: Set automatic refresh interval
- **Export**: Download as PDF or image
- **Sharing**: Share link with team members

---

## Troubleshooting

### Connection Not Auto-Created

If Trino connection wasn't created automatically:

```bash
# Check Superset logs
docker-compose logs superset | grep -i trino

# Manually run initialization
docker exec -it superset python /app/docker/init_trino.py

# Or use CLI to add connection
docker exec -it superset superset set-database-uri \
  --database_name "Trino (Hive Catalog)" \
  --uri "trino://admin@trino:8080/hive/default"
```

### "Connection Refused" Error

Verify Trino is running and accessible:

```bash
# Check Trino status
docker-compose ps trino

# Test Trino from command line
docker exec -it trino trino --execute "SELECT 1"

# Test connectivity from Superset
docker exec -it superset ping trino
docker exec -it superset curl http://trino:8080/ui/
```

### "No catalog named 'hive'" Error

Check Trino catalog configuration:

```bash
# Verify Hive catalog exists
docker exec -it trino trino --execute "SHOW CATALOGS;"

# Check Hive Metastore is running
docker-compose ps hive-metastore
docker-compose logs hive-metastore | tail -20

# Check Trino catalog configuration
docker exec -it trino cat /etc/trino/catalog/hive.properties
```

### Tables Not Showing in Superset

Sync the Trino connection:

1. Go to **Settings → Database Connections**
2. Find "Trino (Hive Catalog)"
3. Click the **Edit** button
4. Go to **Advanced** tab
5. Click **Sync Columns from Source**
6. Wait for sync to complete

Or refresh via command line:
```bash
docker exec superset superset sync-database-columns "Trino (Hive Catalog)"
```

### Queries Timing Out

Increase query timeout:

1. **Settings → Database Connections**
2. Edit "Trino (Hive Catalog)"
3. **SQL Lab** tab
4. Set **SQL Lab Query Timeout**: `300` (seconds)
5. **Async Queries**: Enable if not already

Or optimize your queries:
- Add appropriate WHERE clauses
- Limit result sets with LIMIT
- Use proper indexes
- Partition large tables

### Charts Not Loading

Check browser console for errors:

```bash
# View Superset application logs
docker-compose logs superset | tail -50

# Check for memory issues
docker stats superset

# Restart Superset
docker-compose restart superset
```

### Re-initialize Superset

Complete reset (WARNING: deletes all dashboards):

```bash
# Stop Superset
docker-compose stop superset

# Remove Superset volume
docker volume rm surimi-datagui_superset_data

# Restart Superset (will re-initialize)
docker-compose up -d superset

# Watch logs
docker-compose logs -f superset
```

---

## Security Considerations

### Development vs Production

**Current setup is for DEVELOPMENT:**
- ❌ Default admin credentials (admin/admin)
- ❌ Simple secret key
- ❌ No additional authentication
- ❌ No TLS/HTTPS
- ❌ Wide permissions (DML allowed)

### Production Recommendations

**1. Change Admin Credentials**
```bash
docker exec -it superset superset fab reset-password \
  --username admin --password <strong-password>
```

**2. Set Strong Secret Key**

Edit `.env`:
```bash
# Generate strong secret
SUPERSET_SECRET_KEY=$(openssl rand -base64 42)
```

Restart Superset:
```bash
docker-compose up -d superset
```

**3. Configure Authentication**

Options:
- **LDAP**: Integrate with Active Directory
- **OAuth**: Google, GitHub, Okta
- **SAML**: Enterprise SSO

Edit `superset/superset_config.py` to configure.

See: https://superset.apache.org/docs/configuration/configuring-superset

**4. Restrict Permissions**

Create role-based access:
- Read-only users (no SQL Lab)
- Analyst users (SQL Lab access)
- Admin users (full access)

Use Superset's built-in RBAC:
1. **Settings → List Users**
2. Create roles with specific permissions
3. Assign users to roles

**5. Enable TLS**

Use reverse proxy (nginx/traefik):
```nginx
server {
    listen 443 ssl;
    server_name superset.example.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://localhost:8088;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

**6. Review Connection Settings**

For production:
- Disable `allow_dml` for read-only users
- Restrict schemas/tables that can be accessed
- Set appropriate query timeouts
- Enable query cost estimation
- Configure row-level security if needed

---

## Advanced Configuration

### Custom Visualization Plugins

Add custom visualizations:

```bash
# Install plugin
docker exec superset pip install superset-plugin-chart-word-cloud

# Rebuild frontend assets
docker exec superset superset fab export-dashboards
```

### Caching Configuration

Enable Redis for better performance:

Edit `superset/superset_config.py`:
```python
CACHE_CONFIG = {
    'CACHE_TYPE': 'RedisCache',
    'CACHE_DEFAULT_TIMEOUT': 300,
    'CACHE_KEY_PREFIX': 'superset_',
    'CACHE_REDIS_HOST': 'redis',
    'CACHE_REDIS_PORT': 6379,
}
```

Add Redis to `docker-compose.yml` if not present.

### Email Reports

Configure email for scheduled reports:

Edit `superset/superset_config.py`:
```python
SMTP_HOST = 'smtp.gmail.com'
SMTP_PORT = 587
SMTP_STARTTLS = True
SMTP_SSL = False
SMTP_USER = 'your-email@gmail.com'
SMTP_PASSWORD = 'your-password'
SMTP_MAIL_FROM = 'superset@example.com'
```

### Row-Level Security

Implement row-level security filters:

1. Go to **Security → Row Level Security**
2. Click **+ Row Level Security Filter**
3. Configure:
   - **Table**: Select target table
   - **Filter Type**: Regular
   - **Filter**: SQL WHERE clause
   - **Roles**: Assign to roles

Example filter:
```sql
department = '{{ current_user_department() }}'
```

---

## Integration with SURIMI Data Flow

### Typical Workflow

1. **Data Engineer**: Uploads CSV files to MinIO `/raw/`
2. **Ingestion Service**: Processes CSV → Parquet, registers in Hive Metastore
3. **Data Analyst**: Uses Superset SQL Lab to query tables via Trino
4. **Data Analyst**: Creates datasets from validated tables
5. **Business User**: Views dashboards and visualizations

### Best Practices

**For Data Analysts:**
- Use SQL Lab for exploratory analysis
- Create reusable datasets for common queries
- Document datasets with descriptions
- Use appropriate chart types for data
- Group related charts in dashboards

**For Dashboard Developers:**
- Keep dashboards focused (5-10 charts max)
- Use consistent color schemes
- Add filters for interactivity
- Set appropriate refresh intervals
- Test on different screen sizes

**For Administrators:**
- Monitor query performance
- Review slow query logs
- Set up user roles and permissions
- Enable caching for frequently-accessed data
- Schedule regular backups

---

## Quick Reference

### Common Commands

```bash
# Build and start Superset
docker-compose build superset
docker-compose up -d superset

# View logs
docker-compose logs -f superset

# Access shell
docker exec -it superset bash

# Reset admin password
docker exec superset superset fab reset-password --username admin

# Create admin user
docker exec superset superset fab create-admin

# List users
docker exec superset superset fab list-users

# Export dashboards
docker exec superset superset export-dashboards -f /tmp/dashboards.json

# Import dashboards
docker exec superset superset import-dashboards -p /tmp/dashboards.json

# Sync database
docker exec superset superset sync-database-columns "Trino (Hive Catalog)"
```

### Verification Script

Save as `test_superset.sh`:
```bash
#!/bin/bash

echo "Checking Superset status..."
docker-compose ps superset

echo "Checking Trino connection..."
docker exec superset curl -s http://trino:8080/ui/ | head -5

echo "Checking database connection in Superset..."
docker exec postgres psql -U postgres -d superset -c \
  "SELECT id, database_name, sqlalchemy_uri FROM dbs WHERE database_name LIKE '%Trino%';"

echo "Done!"
```

### Service URLs

- **Superset UI**: http://localhost:8088
- **Trino UI**: http://localhost:8080
- **Login**: admin / admin (change in production!)

---

## Additional Resources

- **Official Superset Docs**: https://superset.apache.org/docs/intro
- **Trino Documentation**: https://trino.io/docs/current/
- **SQLAlchemy-Trino**: https://github.com/trinodb/sqlalchemy-trino
- **QUICKSTART.md**: Getting started with SURIMI DataLab
- **OPERATIONS.md**: Day-to-day operations
- **DEPLOYMENT_CHECKLIST.md**: Production deployment

---

**Last Updated**: December 2025
**Superset Version**: apache/superset:latest
**Trino Driver**: sqlalchemy-trino
