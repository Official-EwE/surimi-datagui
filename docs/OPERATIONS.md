# SURIMI DataLab - Operations Guide

This guide covers day-to-day operational tasks for managing the SURIMI DataLab platform.

## Table of Contents

- [Table and Schema Naming](#table-and-schema-naming)
- [Reset and Maintenance Scripts](#reset-and-maintenance-scripts)
- [Environment Configuration](#environment-configuration)
- [Monitoring and Health Checks](#monitoring-and-health-checks)
- [Common Operations](#common-operations)

---

## Table and Schema Naming

### Schema Naming (Hive)

Schemas are derived from the first folder under `raw/`:

- `raw/fisheries/catches/data.csv` → schema `fisheries`
- `raw/eu-catches/data.csv` → schema `tables` (from `HIVE_DEFAULT_SCHEMA`)

If no folder is present, the pipeline uses `HIVE_DEFAULT_SCHEMA` (default in `.env`: `tables`).

### Table Naming

Table names are determined in this order:

1. `README.txt` (if present) using the `Table:` field.
2. CSV filename (normalized) when no README `Table:` is provided.

**Normalization rules (CSV filename):**
- Remove common prefixes like `input/`, `tmp/`, `temp/`
- Strip leading numeric prefixes
- Replace spaces, dots, and hyphens with underscores
- Lowercase and trim extra underscores
- Truncate to 100 characters

**Example:**
```
raw/fisheries/landings/EU DCF Catches 2023.csv
→ schema: fisheries
→ table: eu_dcf_catches_2023
```

### README Overrides

Use `README.txt` next to the CSV to set a custom name:

```
Title: Mediterranean Landings Data
Table: mediterranean_landings

Schema:
- column1 (TYPE): Description
```

---

## Reset and Maintenance Scripts

Scripts live in `scripts/airflow/` and should be run from the repo root.

### Available Scripts

- `./scripts/airflow/status.sh`
  - Read-only status report (audit, tables, MinIO counts)

- `./scripts/airflow/reset_audit_only.sh`
  - Clears only the ingestion audit table (forces reprocessing)

- `./scripts/airflow/reset_table.sh <table>`
  - Deletes one table, its Parquet data, and related audit entries
  - Accepts `schema.table` or just `table` (uses `HIVE_DEFAULT_SCHEMA`)

- `./scripts/airflow/reset_all.sh`
  - Clears audit records, Hive tables, and MinIO `hive/`, `staging/`, `processed/`
  - Preserves `raw/` uploads

- DataHub helpers (optional):
  - `./scripts/airflow/reset_datahub.sh`
  - `./scripts/airflow/reset_datahub_soft.sh`
  - `./scripts/airflow/reset_datahub_datasets_only.sh`
  - `./scripts/airflow/reset_datahub_nuclear.sh`

See `scripts/airflow/README.md` for detailed behavior and safety notes.

---

## Environment Configuration

Key `.env` settings:

- `MINIO_BUCKET`, `RAW_PREFIX`, `STAGING_PREFIX`, `HIVE_PREFIX`, `PROCESSED_PREFIX`
- `HIVE_DEFAULT_SCHEMA`
- `INGESTION_MODE` (`merge`, `replace`, `append`)
- `AIRFLOW_ADMIN_*` (admin user created by `airflow-init`)
- `AIRFLOW_WEBSERVER_PORT` (default: 8083)
- `JUPYTERHUB_PORT` (default: 8000)

After changing Airflow admin values, re-run:

```bash
docker-compose run --rm airflow-init
```

---

## Monitoring and Health Checks

- Airflow UI: http://localhost:8083
- Superset: http://localhost:8088
- DataHub: http://localhost:3000
- JupyterHub: http://localhost:8000

Common checks:

```bash
# Service health
docker-compose ps

# Airflow scheduler logs
docker-compose logs -f airflow-scheduler

# MinIO contents
docker exec minio mc ls myminio/${MINIO_BUCKET:-data}
```

---

## Common Operations

### Query Tables in Trino

```bash
docker exec -it trino trino --catalog hive
```

```sql
SHOW SCHEMAS FROM hive;
SHOW TABLES FROM hive.tables;
SELECT * FROM hive.tables.your_table LIMIT 10;
```

### Inspect Ingestion Audit

```bash
docker exec postgres psql -U postgres -d datahub -c \
  "SELECT table_name, status, processed_at FROM ingestion_audit ORDER BY processed_at DESC LIMIT 20;"
```

### Re-ingest a Dataset

1. Delete the table (optional): `./scripts/airflow/reset_table.sh schema.table`
2. Upload CSV + README to `raw/`
3. Trigger the Airflow DAG or wait for schedule

