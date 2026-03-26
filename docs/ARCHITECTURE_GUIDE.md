# Data Infrastructure Architecture Guide

## Overview

SURIMI DataLab is a lakehouse-style stack built around a single MinIO bucket, an Airflow ingestion DAG, Hive Metastore for table metadata, and Trino for SQL access. Superset and JupyterHub sit on top for BI and notebooks, while DataHub tracks metadata and lineage.

## Current Architecture (Parquet + Hive + Trino + Postgres)

```
            +------------------------------+
            |          Airflow DAG         |
            |  CSV -> Parquet conversion   |
            +---------------+--------------+
                            |
                            v
                  MinIO (S3-compatible)
             bucket/hive/<schema>/<table>/
                            |
                            |  Parquet data files
                            v
                    +---------------+
                    | Hive Metastore|
                    |  (metadata)   |
                    +-------+-------+
                            |
                            | Thrift
                            v
                      +-----------+
                      |  Trino    |
                      |  (SQL)    |
                      +-----------+
                       /    |     \
                      v     v      v
                 Superset  JupyterHub  DataHub

                Postgres (metadata DBs)
          - hive_metastore (tables/locations)
          - datahub (catalog metadata)
          - superset (BI metadata)
          - airflow-db (Airflow state)
```

## Storage Layout (Single Bucket)

All data lives in one bucket (default: `data`). Prefixes are configurable.

```
bucket/
├── raw/              → CSV upload location (incoming)
├── staging/          → Temporary CSV processing
├── hive/             → Parquet tables (queryable)
│   ├── fisheries/
│   │   ├── catches/
│   │   └── landings/
│   └── tables/
│       └── eu_catches_2023/
└── processed/        → Archived CSV + README
```

Key environment variables:

- `MINIO_BUCKET=data`
- `RAW_PREFIX=raw/`
- `STAGING_PREFIX=staging/`
- `HIVE_PREFIX=hive/`
- `PROCESSED_PREFIX=processed/`
- `HIVE_DEFAULT_SCHEMA=tables`

## Ingestion Flow (Airflow DAG)

1. Scan `raw/` for new CSV files.
2. Parse README metadata (if present) or auto-detect schema from CSV.
3. Validate the CSV against README-defined schema.
4. Move CSV/README to `staging/` (temporary).
5. Convert CSV to Parquet and write to `hive/<schema>/<table>/`.
6. Create or update Hive table metadata.
7. Move original CSV/README to `processed/` (archive).

## Schema & Table Naming

- **Schema**: derived from the first folder under `raw/`. If no folder exists, use `HIVE_DEFAULT_SCHEMA`.
- **Table**: derived from README `Table:` if present, otherwise normalized from the CSV filename.

Examples:
- `raw/fisheries/catches/data.csv` → `schema=fisheries`, `table=data`
- `raw/eu-catches/data.csv` → `schema=tables`, `table=eu_catches` (default schema)

## Service Roles

- **MinIO**: S3-compatible object storage for CSV and Parquet.
- **Airflow**: orchestrates ingestion and metadata sync.
- **Hive Metastore**: stores table metadata in Postgres.
- **Trino**: SQL query engine over Hive tables.
- **Superset**: BI dashboards over Trino.
- **JupyterHub**: multi-user notebooks with OAuth support.
- **DataHub**: dataset catalog, lineage, and ownership.
- **Postgres**: metadata DBs for Hive, DataHub, Superset, Airflow.
- **Elasticsearch & Neo4j**: DataHub search and lineage backend.

## Access Points (Defaults)

- MinIO Console: http://localhost:9001
- Trino: http://localhost:8080
- Superset: http://localhost:8088
- DataHub: http://localhost:3000
- Airflow: http://localhost:8083
- JupyterHub: http://localhost:8000

## Related Docs

- `docs/INGESTION_MODES.md`
- `docs/SCHEMA_NAMING.md`
- `docs/OPERATIONS.md`
- `docs/SUPERSET_SETUP.md`
- `docs/DATAHUB_SETUP.md`
