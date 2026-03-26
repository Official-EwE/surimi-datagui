# Documentation Index

This document provides a roadmap to all documentation in the SURIMI DataLab project.

## 🚀 Quick Start

**New users start here:**
1. [README.md](README.md) - Project overview and architecture
2. [QUICKSTART.md](QUICKSTART.md) - Step-by-step setup guide
3. [OPERATIONS.md](OPERATIONS.md) - Day-to-day operational commands

## 📊 Data Ingestion (Airflow DAG)

**Understanding the CSV to Parquet pipeline:**

### Core Documentation
- **[INGESTION_MODES.md](INGESTION_MODES.md)** - Complete guide to MERGE/REPLACE/APPEND modes
  - File movement pipeline architecture
  - Configuration examples
  - Primary key detection
  - Troubleshooting

- **[SCHEMA_NAMING.md](SCHEMA_NAMING.md)** - Hive schema naming convention
  - Folder structure → schema mapping
  - Two-level vs single-level folders
  - Configuration and examples

- **[SINGLE_BUCKET_REFACTORING.md](SINGLE_BUCKET_REFACTORING.md)** - Single bucket architecture
  - Migration from multi-bucket to single bucket
  - Environment variables reference
  - File flow examples
  - Testing procedures

### Supporting Documentation
- **[CHANGELOG_README_MOVEMENT.md](CHANGELOG_README_MOVEMENT.md)** - README file handling
  - How README files move through the pipeline
  - Metadata tracking
  - Error handling

- **[airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md](airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md)** - DAG deep dive
  - Task-by-task breakdown
  - Code examples
  - Debugging tips

## 🏗️ Architecture & Components

- **[ARCHITECTURE_GUIDE.md](ARCHITECTURE_GUIDE.md)** - System architecture
  - Component interactions
  - Data flow diagrams
  - Parquet/Hive/Trino/Postgres roles
  - Technical stack

- **[CLAUDE.md](CLAUDE.md)** - Development guide for Claude Code
  - Technology stack reference
  - Code organization
  - Common development tasks

## 🔧 Component Setup

### DataHub (Metadata Management)
- **[DATAHUB_SETUP.md](DATAHUB_SETUP.md)** - DataHub installation and configuration
- **[DATAHUB_INTEGRATION_GUIDE.md](DATAHUB_INTEGRATION_GUIDE.md)** - Integration patterns
- **[DATAHUB_SDK_IMPLEMENTATION.md](DATAHUB_SDK_IMPLEMENTATION.md)** - Python SDK usage
- **[AIRFLOW_DATAHUB_INTEGRATION.md](AIRFLOW_DATAHUB_INTEGRATION.md)** - Airflow ↔ DataHub

### Superset (Analytics)
- **[SUPERSET_SETUP.md](SUPERSET_SETUP.md)** - Superset installation
- **[superset/QUICK_REFERENCE.md](superset/QUICK_REFERENCE.md)** - Quick commands
- **[superset/INITIALIZATION_FLOW.md](superset/INITIALIZATION_FLOW.md)** - Bootstrap process

## 🌍 Advanced Topics

- **[DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md)** - Production deployment checklist

## 📁 Storage Architecture

### Current Setup (Single Bucket with Folders)

```
bucket/
├── raw/              → Upload location (temporary)
├── staging/          → CSV processing (temporary)
├── hive/            → Parquet tables (permanent, queryable)
│   ├── fisheries/
│   │   ├── catches/
│   │   └── landings/
│   └── tables/
│       └── eu_catches_2023/
└── processed/        → CSV+README archive (permanent)
```

**Key prefixes (all configurable):**
- `RAW_PREFIX=raw/` - Upload location
- `STAGING_PREFIX=staging/` - Temporary CSV storage
- `HIVE_PREFIX=hive/` - Parquet table storage (NEW!)
- `PROCESSED_PREFIX=processed/` - Archival storage

## 🎯 Common Use Cases

### I want to...

**Ingest a new dataset:**
1. Read [INGESTION_MODES.md](INGESTION_MODES.md) - Configuration
2. Upload CSV + README to `bucket/raw/dataset-name/`
3. Monitor pipeline in Airflow UI

**Change schema naming:**
1. Read [SCHEMA_NAMING.md](SCHEMA_NAMING.md)
2. Set `HIVE_DEFAULT_SCHEMA=surimi` in docker-compose.yml
3. Restart Airflow

**Query data in Trino:**
1. See [OPERATIONS.md](OPERATIONS.md) - Trino commands
2. Connect to Trino: `docker exec -it trino trino`
3. Query: `SELECT * FROM hive.tables.my_dataset`

**View data in Superset:**
1. Read [SUPERSET_SETUP.md](SUPERSET_SETUP.md)
2. Access http://localhost:8088
3. Create charts from Trino datasets

**Explore metadata in DataHub:**
1. Read [DATAHUB_SETUP.md](DATAHUB_SETUP.md)
2. Access http://localhost:3000
3. Browse datasets, lineage, and statistics

**Debug failed ingestion:**
1. Check logs: `docker-compose logs airflow-scheduler`
2. See [airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md](airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md) - Troubleshooting
3. Query audit table: `SELECT * FROM ingestion_audit WHERE status='failed'`

## 🔄 Recent Changes (December 2025)

### Major Refactorings

1. **Single Bucket Architecture** (v2.0)
   - Consolidated from 3 buckets to 1 bucket with folder prefixes
   - See: [SINGLE_BUCKET_REFACTORING.md](SINGLE_BUCKET_REFACTORING.md)

2. **Hive Storage Separation** (v2.1)
   - Parquet files moved from `staging/` to dedicated `hive/` folder
   - Clean separation: CSV (temporary) vs Parquet (permanent)
   - New env var: `HIVE_PREFIX=hive/`

3. **Intelligent Schema Naming** (v2.1)
   - No more "default" schema
   - Folder-based schema extraction: `raw/fisheries/catches/` → `hive.fisheries.catches`
   - See: [SCHEMA_NAMING.md](SCHEMA_NAMING.md)

4. **MERGE/UPSERT Mode** (v1.5)
   - Primary key-based deduplication
   - Replaces APPEND-only behavior
   - See: [INGESTION_MODES.md](INGESTION_MODES.md)

5. **README File Movement** (v1.4)
   - README files now move with CSV files through pipeline
   - Preserved in `processed/` for audit trail
   - See: [CHANGELOG_README_MOVEMENT.md](CHANGELOG_README_MOVEMENT.md)

## 📖 Configuration Reference

### Environment Variables (Airflow)

```yaml
# MinIO bucket configuration
MINIO_BUCKET: data                    # Bucket name (default: 'data')
RAW_PREFIX: raw/                      # Upload location
STAGING_PREFIX: staging/              # Temporary CSV storage
PROCESSED_PREFIX: processed/          # Archival
HIVE_PREFIX: hive/                    # Parquet storage (NEW!)

# Hive schema configuration
HIVE_DEFAULT_SCHEMA: tables           # Default schema name (NEW!)

# Ingestion mode
INGESTION_MODE: merge                 # merge|replace|append (default: merge)

# DataHub integration
DATAHUB_ENABLED: true
DATAHUB_GMS_URL: http://datahub-gms:8080
```

### Port Reference

| Service | Port | Description |
|---------|------|-------------|
| MinIO Console | 9001 | Object storage UI |
| Trino | 8080 | SQL query engine |
| DataHub | 3000 | Metadata management |
| Superset | 8088 | Analytics dashboards |
| Airflow | 8083 | Workflow orchestration |
| JupyterHub | 8000 | Notebooks & analysis |
| PostgreSQL | 5432 | Metadata database |

## 🆘 Getting Help

**For development questions:**
- Check [CLAUDE.md](CLAUDE.md) for code organization
- See [ARCHITECTURE_GUIDE.md](ARCHITECTURE_GUIDE.md) for system design

**For operational issues:**
- See [OPERATIONS.md](OPERATIONS.md) for common commands
- Check [QUICKSTART.md](QUICKSTART.md) for setup issues
- Review logs: `docker-compose logs -f [service-name]`

**For ingestion problems:**
- See [INGESTION_MODES.md](INGESTION_MODES.md) troubleshooting section
- Check [airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md](airflow/dags/README_COMPREHENSIVE_INGESTION_DAG.md)
- Query audit table in PostgreSQL

## 📚 Archive

Older documentation has been moved to `docs/archive/` for reference:
- Historical setup guides
- Migration notes
- Deprecated configurations

## 🔗 External Resources

- [Apache Trino Documentation](https://trino.io/docs/current/)
- [Apache Airflow Documentation](https://airflow.apache.org/docs/)
- [DataHub Documentation](https://datahubproject.io/docs/)
- [Apache Superset Documentation](https://superset.apache.org/docs/intro)
- [MinIO Documentation](https://min.io/docs/minio/linux/index.html)
