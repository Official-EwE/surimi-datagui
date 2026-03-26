# Environment Variables Usage Guide

## Overview

The SURIMI DataLab project now uses a centralized `.env` file for all configuration. This makes it easy to:
- Change settings without editing `docker-compose.yml`
- Maintain different configurations for dev/staging/production
- Keep secrets out of version control
- Share configuration templates with the team

## Quick Start

### 1. Copy the Example File
```bash
cp .env.example .env
```

### 2. Customize for Your Environment
Edit `.env` to change passwords, ports, or other settings:
```bash
nano .env  # or vim, code, etc.
```

### 3. Restart Services
```bash
docker-compose up -d
```

## How It Works

Docker Compose automatically loads `.env` from your project root. Variables are referenced in `docker-compose.yml` using `${VARIABLE_NAME}` syntax.

**Example:**
```yaml
# In docker-compose.yml
environment:
  POSTGRES_USER: ${POSTGRES_USER}
  POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}

# In .env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=mysecretpassword
```

## Important Variables to Change in Production

### Security-Critical Variables
These MUST be changed before deploying to production:

```bash
# DataHub secret for session encryption
DATAHUB_SECRET=your-secure-random-secret

# Superset secret key
SUPERSET_SECRET_KEY=your-secure-random-secret

# Neo4j password
NEO4J_PASSWORD=strong-password-here

# PostgreSQL password
POSTGRES_PASSWORD=strong-password-here

# Airflow Fernet key (for encrypting credentials)
# Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
AIRFLOW_FERNET_KEY=your-generated-fernet-key

# MinIO credentials
MINIO_ROOT_USER=your-username
MINIO_ROOT_PASSWORD=strong-password-here
```

### Performance Tuning Variables

```bash
# Trino JVM heap size
TRINO_JVM_MAX_HEAP=2G  # Increase for larger datasets

# Elasticsearch memory
ES_JAVA_OPTS=-Xms512m -Xmx512m  # Increase for better performance

# Neo4j heap size
NEO4J_HEAP_INITIAL=512m
NEO4J_HEAP_MAX=512m

# Ingestion polling interval (seconds)
INGESTION_POLL_INTERVAL=60  # Decrease for faster ingestion
```

## Using Multiple Environments

### Development
Use the default `.env` file:
```bash
docker-compose up -d
```

### Production
Create a production-specific env file:
```bash
cp .env.example .env.production
# Edit .env.production with production values
docker-compose --env-file .env.production up -d
```

### Staging
```bash
cp .env.example .env.staging
# Edit .env.staging with staging values
docker-compose --env-file .env.staging up -d
```

## Verifying Configuration

### Check What Docker Compose Sees
```bash
docker-compose config
```

This shows the final configuration with all variables substituted.

### Check Specific Service
```bash
docker-compose config | grep -A20 "datahub-frontend:"
```

### Check Environment Variables in Running Container
```bash
docker exec datahub-frontend env | grep DATAHUB
```

## Common Tasks

### Changing Database Password
1. Edit `.env`:
   ```bash
   POSTGRES_PASSWORD=new-password
   ```

2. For existing deployments, also update the database:
   ```bash
   docker exec -it postgres psql -U postgres -c "ALTER USER postgres PASSWORD 'new-password';"
   ```

3. Restart services:
   ```bash
   docker-compose up -d
   ```

### Changing Port Mappings
You can't change internal ports via `.env` (they're hardcoded), but you can change exposed ports:

Add to `.env`:
```bash
SUPERSET_EXTERNAL_PORT=8088
```

Update `docker-compose.yml`:
```yaml
ports:
  - "${SUPERSET_EXTERNAL_PORT}:8088"
```

### Adding New Variables

1. Add to `.env`:
   ```bash
   MY_NEW_VARIABLE=value
   ```

2. Add to `.env.example` with documentation:
   ```bash
   # Description of what this does
   MY_NEW_VARIABLE=default-value
   ```

3. Use in `docker-compose.yml`:
   ```yaml
   environment:
     MY_VAR: ${MY_NEW_VARIABLE}
   ```

## Troubleshooting

### Variables Not Being Substituted
- Ensure `.env` is in the same directory as `docker-compose.yml`
- Check for syntax errors in `.env` (no spaces around `=`)
- Verify variable name matches exactly (case-sensitive)

### Services Failing After Changing Variables
- Check logs: `docker-compose logs service-name`
- Verify configuration: `docker-compose config`
- Ensure dependent services are restarted

### Secrets Exposed in Logs
Docker Compose may show environment variables in logs. For true secret management:
- Use Docker secrets (Swarm mode)
- Use external secret managers (Vault, AWS Secrets Manager)
- Use `.env` files with proper file permissions (chmod 600)

## Best Practices

### DO:
✓ Keep `.env` out of version control (add to `.gitignore`)
✓ Use `.env.example` as a template for team members
✓ Document all variables with comments
✓ Use strong, unique secrets in production
✓ Set restrictive file permissions on `.env` (chmod 600)

### DON'T:
✗ Commit `.env` to git
✗ Use default passwords in production
✗ Share `.env` files via insecure channels
✗ Use production secrets in development
✗ Hardcode secrets in `docker-compose.yml`

## Reference

### All Configuration Categories

1. **MinIO** - Object storage credentials and buckets
2. **PostgreSQL** - Database connections
3. **Hive Metastore** - Catalog configuration
4. **Trino** - Query engine settings
5. **DataHub** - Metadata management
6. **Elasticsearch** - Search and indexing
7. **Neo4j** - Graph database
8. **Kafka** - Message streaming
9. **Superset** - BI and visualization
10. **Airflow** - Workflow orchestration
11. **Ingestion Service** - Data ingestion settings
12. **Jupyter** - Notebook environment

See `.env.example` for complete variable list with descriptions.
