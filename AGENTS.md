# AGENTS.md

## Purpose
This repo is a full data platform for SURIMI, covering ingestion (Airflow), storage (MinIO + Parquet), cataloging (Hive Metastore, DataHub), query/BI (Trino, Superset), notebooks (Jupyter), and supporting metadata/services (Postgres, Elasticsearch, Neo4j).

## Key Files
- README.md
- docs/ARCHITECTURE_GUIDE.md
- docs/INGESTION_MODES.md
- docs/SCHEMA_NAMING.md
- docker-compose.yml
- airflow/dags/comprehensive_csv_ingestion_dag.py

## Architecture Notes
- Parquet data is written to `bucket/hive/<schema>/<table>/` in MinIO.
- Hive Metastore stores table metadata in Postgres (`hive_metastore` DB).
- Trino queries the Hive catalog and reads Parquet from MinIO.
- Postgres also hosts DataHub and Superset metadata; Airflow uses a separate Postgres container.
- User-facing services include DataHub, Superset, and Jupyter (notebooks).

## Services
- MinIO: S3-compatible object storage for raw, staging, hive, and processed data.
- Trino: SQL query engine over the Hive catalog.
- Superset: BI dashboards over Trino.
- DataHub: Metadata catalog, lineage, ownership.
- Airflow: Orchestration for ingestion and metadata sync.
- Jupyter: Notebooks for exploratory analysis.
- Hive Metastore: Table catalog for Trino.
- Postgres: Metadata DBs (hive_metastore, datahub, superset); Airflow has its own DB container.
- Elasticsearch: Search/index for DataHub.
- Neo4j: Graph DB for lineage in DataHub.

## Conventions
- Storage layout and naming are documented in docs/SCHEMA_NAMING.md.
- Use `HIVE_PREFIX=hive/` for Parquet table storage.
- Keep raw CSVs immutable; archive originals in `bucket/processed/` after ingestion.
