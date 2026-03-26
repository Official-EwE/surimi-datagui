# JupyterHub Configuration for SURIMI DataLab

This directory contains the configuration for JupyterHub, the multi-user notebook server for SURIMI DataLab.

## Files

| File | Description |
|------|-------------|
| `Dockerfile` | JupyterHub server image — installs `dockerspawner`, `oauthenticator`, `pyjwt`, and the `mc` MinIO client |
| `jupyterhub_config.py` | Hub configuration: authentication, spawner, volume mounts, MinIO user setup |
| `notebook.Dockerfile` | Per-user notebook image built on `jupyter/datascience-notebook` |
| `notebook-requirements.txt` | Extra Python packages installed in every notebook container |

## Architecture

JupyterHub runs as a single container and spawns an isolated Docker container for each user on login via DockerSpawner. Each user container:

- Is attached to `surimi-network` so it can reach Trino and MinIO directly
- Gets a dedicated named volume (`jupyterhub-user-<username>`) mounted at `/home/jovyan/work` for persistent work
- Optionally mounts a shared read-only directory at `/home/jovyan/work/shared-ro`
- Optionally mounts a shared read-write directory at `/home/jovyan/work/shared-rw`
- Receives MinIO credentials as environment variables (`MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`) injected by the pre-spawn hook

## Volume Layout

```
/home/jovyan/work/              ← rw, per-user named volume (persistent across sessions)
/home/jovyan/work/shared-ro/    ← ro, shared bind mount (all users, read-only)
/home/jovyan/work/shared-rw/    ← rw, shared bind mount (all users, read-write) [optional]
```

| Mount point | Source | Mode | Purpose |
|-------------|--------|------|---------|
| `/home/jovyan/work` | Named volume `jupyterhub-user-<username>` | rw | Personal notebooks and data |
| `/home/jovyan/work/shared-ro` | Host path (`JUPYTERHUB_SHARED_NOTEBOOKS_PATH`) | ro | Shared reference notebooks |
| `/home/jovyan/work/shared-rw` | Host path (`JUPYTERHUB_SHARED_RW_NOTEBOOKS_PATH`) | rw | Collaborative notebooks |

Named volumes are managed by Docker — data persists even when the container is stopped or removed.

## Authentication

Authentication is controlled by `JUPYTERHUB_AUTH_PROVIDER` in `.env`:

| Mode | Value | Description |
|------|-------|-------------|
| **Keycloak SSO** (default) | `keycloak` | Single sign-on — users log in with Keycloak credentials |
| **Dummy** | `dummy` | No password required — for local development only |

### Keycloak SSO — Role Mapping

With Keycloak SSO, access is controlled by Keycloak group membership in the `surimi` realm:

| Keycloak group | JupyterHub access |
|----------------|-------------------|
| `jupyterhub_users` | Can log in and launch a personal notebook server |
| `jupyterhub_admins` | Full admin access — manage all users and servers |

Groups are read from the `groups` claim in the Keycloak JWT (injected by the `oidc-group-membership-mapper` on the `jupyterhub` client).

The `jupyterhub_config.py` decodes the JWT access token directly (bypassing the `/userinfo` endpoint) to avoid HTTP 401 errors caused by Keycloak 25.x dropping the `openid` scope from `defaultClientScopes` on import.

## Notebook Image

The per-user notebook image (`surimi-jupyter-notebook`) is built from `notebook.Dockerfile` on top of `jupyter/datascience-notebook` and adds:

**Pre-installed packages** (`notebook-requirements.txt`):

| Package | Purpose |
|---------|---------|
| `trino` | Connect to the Trino SQL engine |
| `sqlalchemy` | SQLAlchemy dialect for Trino |
| `s3fs` | Read/write files in MinIO (S3-compatible) |
| `pyarrow` | Read Parquet files directly |
| `boto3` | AWS/MinIO SDK for Python |

## Per-User MinIO Setup

Before each user's server starts, JupyterHub automatically:

1. Creates a dedicated MinIO user with a deterministic access key (derived from the username)
2. Sets a secret key derived from `MINIO_USER_SECRET_SALT` + username via HMAC-SHA256
3. Attaches the `minio-processed-readonly` policy to that user (non-fatal if already attached)
4. Injects `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY` as environment variables into the notebook container

Credentials are available directly as environment variables — no file is written to disk.

## Usage

### Starting JupyterHub

```bash
# Start with Keycloak SSO (default)
docker compose up -d jupyterhub keycloak

# View logs
docker compose logs -f jupyterhub
```

### Accessing JupyterHub

1. Open your browser to http://localhost:8000
2. Click **Sign in with Keycloak** and log in with your SURIMI credentials
3. Your notebook server starts automatically and opens JupyterLab

### Connecting to Trino from a Notebook

```python
from trino.dbapi import connect

conn = connect(
    host="trino",
    port=8080,
    user="jovyan",
    catalog="hive",
    schema="tables",
)
cur = conn.cursor()
cur.execute("SHOW TABLES")
print(cur.fetchall())
```

### Connecting to MinIO from a Notebook

```python
import os
import s3fs

fs = s3fs.S3FileSystem(
    key=os.environ["MINIO_ACCESS_KEY"],
    secret=os.environ["MINIO_SECRET_KEY"],
    endpoint_url=f"http://{os.environ.get('MINIO_ENDPOINT', 'minio:9000')}",
    client_kwargs={"verify": False},
)

# List processed files
fs.ls("data/processed/")
```

Or with `boto3`:

```python
import os, boto3

s3 = boto3.client(
    "s3",
    endpoint_url=f"http://{os.environ['MINIO_ENDPOINT']}",
    aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
    aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
)
s3.list_objects_v2(Bucket=os.environ.get("MINIO_BUCKET", "data"))
```

## Environment Variables

Set these in `.env` (copy from `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `JUPYTERHUB_AUTH_PROVIDER` | `keycloak` | Auth mode: `keycloak` or `dummy` |
| `JUPYTERHUB_ADMIN_USERS` | `admin` | Comma-separated local admin usernames |
| `JUPYTERHUB_NOTEBOOK_IMAGE` | `surimi-jupyter-notebook:latest` | Docker image for user containers |
| `JUPYTERHUB_USERS_HOST_PATH` | — | Host path used for per-user named volumes |
| `JUPYTERHUB_SHARED_NOTEBOOKS_PATH` | — | Host path mounted read-only at `/home/jovyan/work/shared-ro` |
| `JUPYTERHUB_SHARED_RW_NOTEBOOKS_PATH` | — | Host path mounted read-write at `/home/jovyan/work/shared-rw` |
| `MINIO_USER_SECRET_SALT` | — | Salt for per-user MinIO key derivation — **change in production** |
| `MINIO_ENDPOINT` | `minio:9000` | MinIO endpoint (internal Docker hostname) |
| `MINIO_BUCKET` | `data` | MinIO bucket name |
| `JUPYTERHUB_OAUTH_CLIENT_ID` | `jupyterhub` | Keycloak client ID |
| `JUPYTERHUB_OAUTH_CLIENT_SECRET` | `jupyterhub-secret` | Keycloak client secret — **change in production** |
| `JUPYTERHUB_OAUTH_AUTHORIZE_URL` | `http://localhost:8180/...` | Browser-facing Keycloak auth URL |
| `JUPYTERHUB_OAUTH_CALLBACK_URL` | `http://localhost:8000/hub/oauth_callback` | OAuth redirect URI |
| `JUPYTERHUB_OAUTH_TOKEN_URL` | `http://keycloak:8080/...` | Internal token exchange URL |
| `JUPYTERHUB_OAUTH_USERDATA_URL` | `http://keycloak:8080/...` | Internal userinfo URL |
| `JUPYTERHUB_OAUTH_ALLOWED_GROUPS` | `jupyterhub_users,jupyterhub_admins` | Keycloak groups allowed to log in |
| `JUPYTERHUB_OAUTH_ADMIN_GROUPS` | `jupyterhub_admins` | Keycloak groups granted admin rights |

## Rebuilding After Changes

```bash
# Rebuild the JupyterHub server image (after changing Dockerfile or jupyterhub_config.py)
docker compose build jupyterhub
docker compose up -d jupyterhub

# Rebuild the notebook image (after changing notebook.Dockerfile or notebook-requirements.txt)
docker compose build jupyterhub-notebook
# Remove stale user containers so they pick up the new image on next login
docker rm -f $(docker ps -aq --filter "name=jupyter-")
docker compose restart jupyterhub
```

## Troubleshooting

### Login fails / "403 Forbidden"

The user's Keycloak account is not in an allowed group. Add them to `jupyterhub_users` or `jupyterhub_admins` in the Keycloak admin console at http://localhost:8180.

### "HTTP 401 Unauthorized" on `/hub/oauth_callback`

Usually caused by Keycloak rejecting the `/userinfo` call. The config works around this by decoding the JWT directly — verify that `JUPYTERHUB_OAUTH_TOKEN_URL` uses the internal Docker hostname (`keycloak:8080`), not `localhost:8180`.

### User container fails to start

```bash
# Check spawner logs
docker compose logs jupyterhub | grep -i error

# Check if the notebook image exists
docker images surimi-jupyter-notebook

# Rebuild if missing
docker compose build jupyterhub-notebook
```

### Permission denied errors inside the notebook container

With `DockerSpawner.remove = False` (the default), Docker reuses existing containers across sessions. Stale root-owned directories can accumulate in the container's writable layer. To fix:

```bash
# Remove all stale user containers (users will get fresh containers on next login)
docker rm -f $(docker ps -aq --filter "name=jupyter-")
```

This is safe — personal notebooks are stored in named volumes, which are NOT deleted by `docker rm`.

### MinIO credentials not available in notebook

Verify that `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` are set in `.env` and that MinIO is healthy:

```bash
docker compose ps minio
docker compose logs jupyterhub | grep -i minio
```

## Security Notes

For production deployments:

1. Set a strong `JUPYTERHUB_OAUTH_CLIENT_SECRET` (must match the value in `keycloak/surimi-realm.json`)
2. Change `MINIO_USER_SECRET_SALT` to a long random string
3. Enable HTTPS/TLS for JupyterHub and Keycloak
4. Set `c.DockerSpawner.remove = True` to automatically remove stopped user containers
