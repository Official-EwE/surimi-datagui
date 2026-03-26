# SURIMI DataLab - Deployment Checklist

## Pre-Deployment

- [ ] Docker & Docker Compose installed
- [ ] At least 8GB RAM available
- [ ] At least 20GB free disk space
- [ ] Ports available:
  - [ ] 9000/9001 (MinIO)
  - [ ] 8080 (Trino)
  - [ ] 8088 (Superset)
  - [ ] 3000 (DataHub)
  - [ ] 8083 (Airflow)
  - [ ] 8000 (JupyterHub)

## Initial Setup

- [ ] Clone or download this repo
- [ ] Copy `.env.example` to `.env` (if needed)
- [ ] Review `.env` values (ports, credentials, prefixes)

## Deploy

- [ ] Build Superset image (first run only):
  ```bash
  docker-compose build superset
  ```
- [ ] Start services:
  ```bash
  docker-compose up -d
  ```
- [ ] Verify container health:
  ```bash
  docker-compose ps
  ```

## MinIO Bootstrap

- [ ] Confirm the `data` bucket exists (or `MINIO_BUCKET` if overridden)
- [ ] Confirm prefix folders exist: `raw/`, `staging/`, `processed/` (hive/ appears after ingestion)
- [ ] Confirm `minio-processed-readonly` policy exists

## Airflow

- [ ] Open Airflow: http://localhost:8083
- [ ] Login using `.env` values (AIRFLOW_ADMIN_*)
- [ ] Confirm DAG `comprehensive_csv_ingestion_dag` is present

## Superset

- [ ] Open Superset: http://localhost:8088
- [ ] Login with `admin/admin` (default)
- [ ] Verify Trino connection exists (created automatically)
- [ ] If needed, select schema `tables` (or your `HIVE_DEFAULT_SCHEMA`)

## DataHub

- [ ] Open DataHub: http://localhost:3000
- [ ] Login with `datahub/datahub`

## JupyterHub

- [ ] Open JupyterHub: http://localhost:8000
- [ ] Sign in using your configured OAuth provider

## Ingestion Smoke Test

- [ ] Upload a CSV (and optional README.txt) to `data/raw/`
- [ ] Watch Airflow logs: `docker-compose logs -f airflow-scheduler`
- [ ] Confirm Parquet written to `data/hive/<schema>/<table>/`
- [ ] Query in Trino:
  ```bash
  docker exec -it trino trino --catalog hive
  ```
  ```sql
  SHOW TABLES FROM hive.tables;
  SELECT * FROM hive.tables.your_table LIMIT 10;
  ```
