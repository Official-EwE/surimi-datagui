# Superset Configuration for SURIMI DataLab

This directory contains the configuration for Apache Superset, the BI and analytics platform for SURIMI DataLab.

## Files

- **Dockerfile**: Custom Superset image with Trino driver pre-installed
- **superset_config.py**: Superset configuration file
- **init_trino.py**: Python script to automatically add Trino database connection
- **docker-entrypoint.sh**: Custom entrypoint that initializes Superset and adds Trino connection

## Authentication

Superset supports two authentication modes, controlled by `SUPERSET_AUTH_PROVIDER` in `.env`:

| Mode | Value | Description |
|------|-------|-------------|
| **Keycloak SSO** (default) | `keycloak` | Single sign-on via Keycloak — all SURIMI users log in with their Keycloak credentials |
| **Local DB** | `db` | Traditional username/password managed by Superset itself |

With Keycloak SSO, Superset roles are mapped automatically from Keycloak realm roles:

| Keycloak role | Superset role | Access |
|---------------|---------------|--------|
| `superset_admin` | Admin | Full administration |
| `superset_editor` | `superset_editor` | SQL Lab, charts, dashboards — no database connection management |
| `superset_viewer` | `superset_viewer` | View dashboards and charts — no create, edit, or delete |

Users must belong to the matching Keycloak group (`superset_admins`, `superset_editors`, `superset_viewers`) in the `surimi` realm.

> **Note:** `superset_editor` and `superset_viewer` are **custom roles** that must be created before users log in. See [Bootstrapping Custom Roles](#bootstrapping-custom-roles) below.

## Bootstrapping Custom Roles

The `superset_editor` and `superset_viewer` roles do not exist in a fresh Superset installation. Run the bootstrap script once after the container is up to create them:

```bash
python scripts/bootstrap_superset_roles.py
```

The script pipes a Python snippet into the running Superset container via `docker exec` and uses Superset's internal security manager to set the permissions directly.

### What the roles contain

| Role | Based on | Permissions |
|------|----------|-------------|
| `superset_editor` | Alpha + `sql_lab` | Full SQL Lab, chart and dashboard creation — identical to Alpha with explicit SQL Lab access |
| `superset_viewer` | Gamma | Read-only access — can view dashboards and charts; all write/add/edit/delete permissions removed |

### When to re-run

Re-run the script whenever:
- Superset is upgraded and the Alpha/Public permission set changes
- You want to adjust what editors or viewers can do
- A fresh Superset volume is created (roles are stored in the database)

### Custom container name

If your Superset container is not named `superset`, pass the name via an environment variable:

```bash
SUPERSET_CONTAINER=my_superset python scripts/bootstrap_superset_roles.py
```

## Automatic Trino Connection

When Superset starts, it will automatically:

1. Initialize the Superset database schema
2. Add a Trino database connection named "Trino (Hive Catalog)"

> **Note:** With Keycloak SSO (`SUPERSET_AUTH_PROVIDER=keycloak`), there is no local `admin/admin` account — log in via Keycloak using your SURIMI credentials. With DB mode, an `admin` user (password: `admin`) is created on first start.

The Trino connection is configured with:
- **Database Name**: Trino (Hive Catalog)
- **Connection URI**: `trino://admin@trino:8080/hive/${TRINO_SCHEMA}`
- **Catalog**: hive
- **Schema**: from `TRINO_SCHEMA` (default: `default`; set to `tables` to match `HIVE_DEFAULT_SCHEMA`)
- **SQL Lab enabled**: Yes
- **Async queries**: Yes

## Usage

### Starting Superset

```bash
# Build and start Superset
docker-compose up -d superset

# View logs
docker-compose logs -f superset
```

### Accessing Superset

1. Open your browser to http://localhost:8088
2. Login:
   - **Keycloak SSO** (default): click "Sign in with Keycloak" and use your SURIMI credentials
   - **DB mode** (`SUPERSET_AUTH_PROVIDER=db`): `admin` / `admin`

### Using Trino in SQL Lab

1. Go to **SQL Lab** > **SQL Editor**
2. Select **Trino (Hive Catalog)** from the database dropdown
3. Select your schema (default: `tables` in `.env`)
4. Run queries:

```sql
-- Show all tables
SHOW TABLES FROM hive.tables;

-- Query a specific table
SELECT * FROM hive.tables.your_table LIMIT 10;

-- Describe table structure
DESCRIBE hive.tables.your_table;
```

### Creating Visualizations

1. Go to **Data** > **Datasets**
2. Click **+ Dataset**
3. Select:
   - **Database**: Trino (Hive Catalog)
   - **Schema**: default
   - **Table**: (select your table)
4. Click **Create Dataset and Create Chart**

### Managing the Trino Connection

To view or edit the Trino connection:

1. Go to **Settings** > **Database Connections**
2. Find "Trino (Hive Catalog)"
3. Click the edit icon to modify settings

## Rebuilding After Changes

If you modify any configuration files:

```bash
# Rebuild Superset container
docker-compose build superset

# Restart with new configuration
docker-compose up -d superset
```

## Troubleshooting

### Connection Not Auto-Created

If the Trino connection wasn't automatically created, you can add it manually:

1. Go to **Settings** > **Database Connections**
2. Click **+ Database**
3. Select **Trino** from the list
4. Enter connection details:
   - **Display Name**: Trino (Hive Catalog)
   - **SQLAlchemy URI**: `trino://admin@trino:8080/hive/<schema>`
5. Click **Test Connection**
6. Click **Connect**

### Re-run Initialization

To re-run the Trino initialization script:

```bash
docker exec -it superset python /app/docker/init_trino.py
```

### Check Logs

```bash
# View Superset logs
docker-compose logs -f superset

# Check if Trino is healthy
docker-compose ps trino
docker exec -it trino trino --execute "SHOW CATALOGS"
```

### Reset Superset

To completely reset Superset (WARNING: deletes all dashboards and configurations):

```bash
# Stop Superset
docker-compose stop superset

# Remove volume
docker volume rm datagui_claude_version_superset_data

# Restart
docker-compose up -d superset
```

## Environment Variables

Set these in `.env` (copy from `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `SUPERSET_SECRET_KEY` | `dev-secret-key` | Session encryption key — **change in production** |
| `SUPERSET_DB_URI` | `postgresql://...` | PostgreSQL connection for Superset metadata |
| `SUPERSET_AUTH_PROVIDER` | `keycloak` | Auth mode: `keycloak` or `db` |
| `SUPERSET_OAUTH_CLIENT_ID` | `superset` | Keycloak client ID |
| `SUPERSET_OAUTH_CLIENT_SECRET` | `superset-secret` | Keycloak client secret — **change in production** |
| `SUPERSET_OAUTH_SCOPE` | `openid email profile roles` | OIDC scopes |
| `SUPERSET_OAUTH_AUTHORIZE_URL` | `http://localhost:8180/...` | Browser-facing Keycloak auth URL |
| `SUPERSET_OAUTH_TOKEN_URL` | `http://keycloak:8080/...` | Internal token exchange URL |
| `SUPERSET_OAUTH_USERDATA_URL` | `http://keycloak:8080/...` | Internal userinfo URL |
| `SUPERSET_OAUTH_JWKS_URL` | `http://keycloak:8080/...` | Keycloak public key endpoint |

## Security Notes

**IMPORTANT**: Default values are for development only. For production deployments:

1. Set a strong `SUPERSET_SECRET_KEY` (generate with `openssl rand -base64 42`)
2. Change `SUPERSET_OAUTH_CLIENT_SECRET` to a strong random value (must match Keycloak)
3. Use Keycloak SSO (`SUPERSET_AUTH_PROVIDER=keycloak`) — do not rely on DB auth in production
4. Enable HTTPS/TLS for both Superset and Keycloak
5. Review and restrict database permissions

See `DEPLOYMENT_CHECKLIST.md` in the project root for more security considerations.
