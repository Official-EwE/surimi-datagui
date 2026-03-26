# Superset Initialization Flow

This document visualizes how Superset initializes with the Trino database connection.

## Container Startup Sequence

```
┌─────────────────────────────────────────────────────────────┐
│  docker-compose up -d superset                              │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  Dockerfile: Build custom Superset image                   │
│  • Install Trino driver (trino, sqlalchemy-trino)          │
│  • Copy config files to /app/docker/                       │
│  • Set SUPERSET_CONFIG_PATH                                │
│  • Set custom ENTRYPOINT                                   │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  Wait for Dependencies                                      │
│  ✓ postgres: service_healthy                               │
│  ✓ trino: service_healthy                                  │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  ENTRYPOINT: /app/docker/docker-entrypoint.sh              │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
        ┌────────────────────┴────────────────────┐
        │                                         │
        ▼                                         ▼
┌──────────────────┐                    ┌──────────────────┐
│  Step 1          │                    │  Step 2          │
│  Create Admin    │                    │  Database        │
│  superset fab    │───────────────────▶│  Upgrade         │
│  create-admin    │                    │  superset db     │
│                  │                    │  upgrade         │
│  Username: admin │                    │                  │
│  Password: admin │                    │  Applies schema  │
└──────────────────┘                    │  migrations to   │
        │                               │  PostgreSQL      │
        │                               └──────────────────┘
        │                                         │
        └────────────────┬────────────────────────┘
                         │
                         ▼
                ┌──────────────────┐
                │  Step 3          │
                │  Initialize      │
                │  superset init   │
                │                  │
                │  Load roles,     │
                │  permissions     │
                └────────┬─────────┘
                         │
                         ▼
                ┌──────────────────────────────────────────┐
                │  Step 4                                  │
                │  Run Trino Initialization                │
                │  python /app/docker/init_trino.py        │
                └────────┬─────────────────────────────────┘
                         │
                         ▼
        ┌────────────────┴────────────────────┐
        │                                     │
        ▼                                     ▼
┌──────────────────┐                  ┌──────────────────┐
│  Wait for        │                  │  Check if        │
│  Superset DB     │                  │  Connection      │
│  Ready           │─────────────────▶│  Exists          │
│                  │                  │                  │
│  Try Database.   │                  │  Query for:      │
│  query.first()   │                  │  "Trino (Hive    │
│                  │                  │   Catalog)"      │
│  Max 30 retries  │                  └──────────────────┘
│  2s between      │                            │
└──────────────────┘                            │
                                                │
                         ┌──────────────────────┴──────────────────────┐
                         │                                             │
                         ▼                                             ▼
                  ┌──────────────┐                            ┌──────────────┐
                  │  NOT Found   │                            │  Found       │
                  │  Create New  │                            │  Skip        │
                  │  Connection  │                            │  Creation    │
                  └──────┬───────┘                            └──────┬───────┘
                         │                                            │
                         ▼                                            │
        ┌────────────────────────────────┐                           │
        │  Database(                     │                           │
        │    database_name=              │                           │
        │      "Trino (Hive Catalog)",  │                           │
        │    sqlalchemy_uri=             │                           │
        │      "trino://admin@trino:     │                           │
        │       8080/hive/default",      │                           │
        │    expose_in_sqllab=True,      │                           │
        │    allow_run_async=True,       │                           │
        │    allow_dml=True              │                           │
        │  )                             │                           │
        │                                │                           │
        │  db.session.add(trino_db)      │                           │
        │  db.session.commit()           │                           │
        └────────────────┬───────────────┘                           │
                         │                                            │
                         └──────────────────┬─────────────────────────┘
                                            │
                                            ▼
                                ┌────────────────────┐
                                │  Log Results       │
                                │  ✓ Connection      │
                                │    created/exists  │
                                └─────────┬──────────┘
                                          │
                                          ▼
                                ┌────────────────────┐
                                │  Step 5            │
                                │  Start Webserver   │
                                │  superset run      │
                                │  -p 8088           │
                                │  -h 0.0.0.0        │
                                └─────────┬──────────┘
                                          │
                                          ▼
                                ┌────────────────────┐
                                │  Superset Ready!   │
                                │  http://localhost: │
                                │  8088              │
                                │                    │
                                │  • SQL Lab         │
                                │  • Dashboards      │
                                │  • Trino access    │
                                └────────────────────┘
```

## Key Components

### 1. Dockerfile (`superset/Dockerfile`)
**Purpose**: Builds custom Superset image with Trino support

**Actions**:
- Installs `trino` and `sqlalchemy-trino` Python packages
- Copies `superset_config.py`, `init_trino.py`, `docker-entrypoint.sh`
- Sets `SUPERSET_CONFIG_PATH` environment variable
- Makes entrypoint executable
- Sets proper permissions

### 2. Docker Entrypoint (`superset/docker-entrypoint.sh`)
**Purpose**: Orchestrates initialization sequence

**Steps**:
1. Create admin user (skip if exists)
2. Upgrade database schema
3. Initialize Superset (roles, permissions)
4. Run Trino initialization script
5. Start web server

### 3. Trino Initialization (`superset/init_trino.py`)
**Purpose**: Automatically add Trino database connection

**Logic**:
```python
def wait_for_superset():
    # Retry up to 30 times (60 seconds total)
    # Check if Database.query.first() succeeds
    # Return True when ready

def add_trino_connection():
    # Check if "Trino (Hive Catalog)" exists
    # If not exists:
    #   Create Database object with Trino URI
    #   Add to session and commit
    # Log results
```

### 4. Superset Config (`superset/superset_config.py`)
**Purpose**: Configure Superset application

**Settings**:
- `SECRET_KEY`: Session encryption key
- `SQLALCHEMY_DATABASE_URI`: PostgreSQL connection for metadata
- `WTF_CSRF_ENABLED`: CSRF protection
- `ROW_LIMIT`: Default query row limit

## Dependency Tree

```
superset service
    │
    ├── depends_on: postgres (condition: healthy)
    │       │
    │       └── Provides metadata storage for:
    │           • Superset application data
    │           • Database connections
    │           • Users, roles, permissions
    │           • Dashboards, charts, datasets
    │
    └── depends_on: trino (condition: healthy)
            │
            └── Provides query engine for:
                • Hive catalog access
                • Distributed SQL queries
                • Data from MinIO via Hive Metastore
```

## Health Check Flow

```
Superset Container Started
    │
    ▼
┌─────────────────────────────────────┐
│  Health Check (every 30s)           │
│  curl -f http://localhost:8088/     │
│  health                             │
│                                     │
│  start_period: 60s                  │
│  (grace period for initialization)  │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────┐      ┌────────────────────┐
│  Returns 200 OK     │      │  Returns error     │
│  ✓ Healthy          │      │  ✗ Unhealthy       │
│                     │      │                    │
│  Ready for traffic  │      │  Keep retrying     │
└─────────────────────┘      │  (max 5 retries)   │
                             └────────────────────┘
```

## Database Connection Testing

### From Superset UI

```
Login (admin/admin)
    │
    ▼
Settings → Database Connections
    │
    ▼
Find "Trino (Hive Catalog)"
    │
    ▼
Click "Test Connection"
    │
    ├──▶ Success: "Connection looks good!"
    │
    └──▶ Failure: Shows error message
```

### From SQL Lab

```
SQL Lab → SQL Editor
    │
    ▼
Select Database: "Trino (Hive Catalog)"
    │
    ▼
Select Schema: "default"
    │
    ▼
Write Query: "SHOW TABLES;"
    │
    ▼
Click "Run"
    │
    ├──▶ Success: Returns list of tables
    │
    └──▶ Failure: Shows error in results pane
```

## Error Recovery

### Connection Creation Fails

```
init_trino.py detects failure
    │
    ▼
Logs error to stderr
    │
    ▼
Returns non-zero exit code
    │
    ▼
Entrypoint script continues anyway
(allows manual connection creation)
    │
    ▼
Superset starts normally
    │
    ▼
User can manually add connection in UI
```

### Database Not Ready

```
wait_for_superset() fails after max retries
    │
    ▼
Script exits with code 1
    │
    ▼
Entrypoint script catches error
    │
    ▼
Superset web server doesn't start
    │
    ▼
Container marked as unhealthy
    │
    ▼
docker-compose will retry container start
```

## Network Communication

```
┌─────────────┐         ┌─────────────┐         ┌─────────────┐
│  Superset   │         │   Trino     │         │ Hive Meta-  │
│  Container  │         │  Container  │         │   store     │
│             │         │             │         │             │
│  Port 8088  │────────▶│  Port 8080  │────────▶│  Port 9083  │
└─────────────┘         └─────────────┘         └─────────────┘
      │                       │                        │
      │                       │                        │
      └───────────────────────┴────────────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │  data-network   │
                    │  (Docker bridge)│
                    └─────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │   PostgreSQL    │
                    │   Port 5432     │
                    │                 │
                    │  • superset DB  │
                    │  • hive meta DB │
                    └─────────────────┘
```

## File System Layout

```
/app/  (Superset installation)
│
├── docker/
│   ├── pythonpath_dev/
│   │   └── superset_config.py      ← Custom configuration
│   │
│   ├── init_trino.py               ← Initialization script
│   └── docker-entrypoint.sh        ← Custom entrypoint
│
├── .venv/
│   └── lib/python3.10/site-packages/
│       ├── trino/                  ← Trino Python client
│       └── sqlalchemy_trino/       ← SQLAlchemy dialect
│
└── superset/
    └── (Superset application code)
```

## Environment Variables

```
┌──────────────────────────────────────────────────────────┐
│  Set in docker-compose.yml                               │
├──────────────────────────────────────────────────────────┤
│                                                          │
│  SUPERSET_SECRET_KEY                                     │
│      ↓                                                   │
│  Used by: superset_config.py                            │
│  Purpose: Session encryption, CSRF tokens               │
│                                                          │
│  SQLALCHEMY_DATABASE_URI                                │
│      ↓                                                   │
│  Used by: superset_config.py                            │
│  Purpose: PostgreSQL connection for Superset metadata   │
│                                                          │
│  SUPERSET_CONFIG_PATH (set in Dockerfile)               │
│      ↓                                                   │
│  Value: /app/docker/pythonpath_dev/superset_config.py   │
│  Purpose: Tell Superset where to find custom config     │
└──────────────────────────────────────────────────────────┘
```

## Trino Connection String Breakdown

```
trino://admin@trino:8080/hive/default
│       │     │     │    │    │
│       │     │     │    │    └─ Default schema
│       │     │     │    └────── Catalog (hive)
│       │     │     └─────────── Port
│       │     └───────────────── Hostname (Docker service name)
│       └─────────────────────── Username
└─────────────────────────────── Protocol (Trino SQLAlchemy dialect)
```

## Testing Points

### 1. Container Level
```bash
docker-compose ps superset          # Should show "healthy"
docker-compose logs superset        # Check for errors
```

### 2. Network Level
```bash
docker exec superset ping trino     # Should respond
docker exec superset curl http://trino:8080/ui/  # Should return HTML
```

### 3. Database Level
```bash
docker exec postgres psql -U postgres -d superset \
  -c "SELECT database_name FROM dbs;"
# Should list "Trino (Hive Catalog)"
```

### 4. Application Level
```bash
./superset/test_trino_connection.sh  # Automated test
# Or manually access http://localhost:8088
```

## Troubleshooting Decision Tree

```
Superset not starting?
    │
    ├─▶ Check logs: docker-compose logs superset
    │
    ├─▶ Check dependencies:
    │   docker-compose ps postgres trino
    │
    └─▶ Check ports: netstat -an | grep 8088

Superset started but no Trino connection?
    │
    ├─▶ Check init script logs:
    │   docker-compose logs superset | grep init_trino
    │
    ├─▶ Manually run initialization:
    │   docker exec superset python /app/docker/init_trino.py
    │
    └─▶ Check database:
    │   docker exec postgres psql -U postgres -d superset \
    │     -c "SELECT * FROM dbs WHERE database_name LIKE '%Trino%';"

Trino connection exists but queries fail?
    │
    ├─▶ Test Trino directly:
    │   docker exec trino trino --execute "SELECT 1"
    │
    ├─▶ Check Hive catalog:
    │   docker exec trino trino --execute "SHOW CATALOGS"
    │
    └─▶ Check network:
        docker exec superset ping trino
```

---

**For detailed usage instructions, see**: `superset/README.md`
**For full setup guide, see**: `SUPERSET_TRINO_SETUP.md`
**For quick commands, see**: `superset/QUICK_REFERENCE.md`
