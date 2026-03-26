# Airflow DataHub SDK Integration - Implementation Complete

**Status**: ✅ **FULLY IMPLEMENTED**

**Date**: 2025-12-13

---

## Overview

The SURIMI DataLab Airflow DAG (`comprehensive_csv_ingestion`) now **automatically emits metadata to DataHub** for every CSV file processed. This includes full dataset properties, schema metadata, tags, and **complete lineage tracking** from CSV → Parquet → Hive tables.

---

## What Was Implemented

### Files Modified

1. **`airflow/requirements.txt`** (MODIFIED)
   - Added `acryl-datahub>=0.12.0` dependency

2. **`airflow/dags/comprehensive_csv_ingestion_dag.py`** (MODIFIED)
   - Task 7: `ingest_metadata_to_datahub` - Replaced placeholder code with full DataHub SDK implementation
   - Complete metadata emission with properties, schema, tags, and lineage
   - Graceful error handling (non-fatal if DataHub unavailable)

3. **`docker-compose.yml`** (MODIFIED)
   - Added DataHub environment variables to `airflow-scheduler` and `airflow-webserver`:
     - `DATAHUB_GMS_URL`: http://surimi-datagui-datahub-gms-1:8080
     - `DATAHUB_ENABLED`: true (default)

---

## How It Works

### Comprehensive Ingestion DAG Flow

```
┌────────────────────────────────────────────────────────────────┐
│  1. scan_raw_bucket                                             │
│     - Scans MinIO raw bucket for CSV files                     │
│     - Finds README files in same/parent folders                │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  2. filter_unprocessed_files                                   │
│     - Checks PostgreSQL audit table                            │
│     - Filters out already processed files                      │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  3. process_csv_files                                          │
│     - Downloads CSV and README from MinIO                      │
│     - Parses README or auto-detects schema                     │
│     - Validates CSV structure                                  │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  4. move_to_staging                                            │
│     - Moves CSV from raw → staging bucket                      │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  5. convert_to_parquet                                         │
│     - Converts CSV to Parquet with type conversion             │
│     - Uploads to hive/{schema}/{table}/ structure              │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  6. create_hive_tables                                         │
│     - Creates external Hive tables via Trino                   │
│     - Points to Parquet files in hive/                         │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  7. ingest_metadata_to_datahub ★ ENHANCED ★                    │
│     - Emits complete metadata using DataHub Python SDK         │
│     - Dataset properties (name, description, custom props)     │
│     - Full schema with column types & descriptions             │
│     - Tags: surimi, airflow-ingestion, parquet, etc.           │
│     - Lineage: CSV → Parquet → Hive (complete graph)           │
└────────────────────┬───────────────────────────────────────────┘
                     │
                     ↓
┌────────────────────────────────────────────────────────────────┐
│  8. refresh_superset                                           │
│  9. move_to_processed                                          │
│  10. record_audit                                              │
│  11. cleanup_temp_files                                        │
└────────────────────────────────────────────────────────────────┘
```

---

## DataHub Metadata Emitted

For each successfully ingested CSV file, the following metadata is sent to DataHub:

### 1. **Dataset Properties**
- **Dataset URN**: `urn:li:dataset:(urn:li:dataPlatform:hive,{schema}.{table},PROD)`
- **Name**: Table name (e.g., `fish_landings`)
- **Description**: From README or title field
- **URI**: `s3a://data/hive/{parquet_path}`
- **Custom Properties**:
  - `source_file`: Original CSV object name
  - `row_count`: Number of rows in dataset
  - `readme_path`: Path to README file (if available)
  - `parquet_path`: Path to Parquet file in hive/
  - `ingestion_timestamp`: UTC timestamp
  - `ingestion_pipeline`: "Airflow - comprehensive_csv_ingestion"
  - `bucket`: "data"

### 2. **Schema Metadata**
- **Platform**: Hive
- **Schema Name**: Table name
- **Version**: 0 (increments on schema changes)
- **Fields**: Full column list with:
  - Field path (column name)
  - Native data type (SQL type)
  - DataHub type (String, Number, Boolean, Date, Time)
  - Description (from README if available)
  - Nullable: true

### 3. **Tags**
- `surimi` - Project identifier
- `airflow-ingestion` - Ingestion pipeline marker
- `parquet` - Data format
- `readme-documented` - Added if README was found

### 4. **Data Lineage** ★ FULL IMPLEMENTATION ★

Complete lineage graph showing data flow:

```
┌─────────────────────────────────┐
│  CSV File (S3)                  │
│  urn:li:dataset:(urn:li:data... │
│  Platform: s3                   │
│  Name: {object_name}            │
└─────────────┬───────────────────┘
              │
              │ TRANSFORMED (Airflow)
              ↓
┌─────────────────────────────────┐
│  Parquet File (S3)              │
│  urn:li:dataset:(urn:li:data... │
│  Platform: s3                   │
│  Name: {parquet_path}           │
└─────────────┬───────────────────┘
              │
              │ TRANSFORMED (Airflow)
              ↓
┌─────────────────────────────────┐
│  Hive Table                     │
│  urn:li:dataset:(urn:li:data... │
│  Platform: hive                 │
│  Name: {schema}.{table}         │
└─────────────────────────────────┘
```

**Actor**: `urn:li:corpuser:airflow`

---

## Configuration

### Environment Variables

Both `airflow-scheduler` and `airflow-webserver` services now have:

| Variable | Default | Description |
|----------|---------|-------------|
| `DATAHUB_GMS_URL` | `http://surimi-datagui-datahub-gms-1:8080` | DataHub GMS server URL |
| `DATAHUB_ENABLED` | `true` | Enable/disable DataHub emission |
| `DATAHUB_TOKEN` | (none) | DataHub access token (if auth enabled) |

### Disabling DataHub Integration

If you need to temporarily disable DataHub emission:

```bash
# Set environment variable in .env file
DATAHUB_ENABLED=false

# Or in docker-compose.yml
environment:
  DATAHUB_ENABLED: false

# Restart Airflow services
docker-compose restart airflow-scheduler airflow-webserver
```

The DAG will continue to work normally, just without emitting metadata.

---

## Implementation Details

### Task 7: `ingest_metadata_to_datahub`

**Location**: `airflow/dags/comprehensive_csv_ingestion_dag.py:703-941`

**Key Features**:

1. **DataHub SDK Import**
   - Imports all necessary DataHub schema classes
   - Initializes `DatahubRestEmitter` with GMS URL
   - Graceful fallback if SDK not available

2. **Type Mapping Helper Function**
   ```python
   def map_type_to_datahub(sql_type):
       # Maps SQL types to DataHub SchemaFieldDataTypeClass
       # VARCHAR → String, BIGINT → Number, etc.
   ```

3. **Metadata Emission Loop**
   - Iterates through all processed metadata from previous task
   - Emits 4 aspects per dataset:
     a. Dataset Properties (MCP)
     b. Schema Metadata (MCP)
     c. Global Tags (MCP)
     d. Upstream Lineage (MCP)

4. **Error Handling**
   - Non-fatal errors (logs warning, continues pipeline)
   - Passes metadata to next task even if DataHub fails
   - Handles `ImportError` if SDK not installed

### Code Example

```python
# Create dataset URN
dataset_urn = make_dataset_urn(
    platform='hive',
    name=f"{schema_name}.{table_name}",
    env='PROD'
)

# Emit dataset properties
dataset_properties = DatasetPropertiesClass(
    name=table_name,
    description=description or title or f"Auto-ingested table: {table_name}",
    customProperties=custom_properties,
    uri=f"s3a://data/hive/{parquet_path}"
)

emitter.emit_mcp(
    entity_urn=dataset_urn,
    aspect_name="datasetProperties",
    aspect=dataset_properties
)
```

---

## Verification & Testing

### 1. Check Airflow Task Logs

```bash
# Access Airflow UI
# URL: http://localhost:8083
# Navigate to DAG: comprehensive_csv_ingestion
# Click on task: ingest_metadata_to_datahub
# View logs

# Or via Docker
docker exec airflow-scheduler airflow tasks test comprehensive_csv_ingestion ingest_metadata_to_datahub 2025-12-13
```

**Expected logs**:
```
DataHub emitter initialized: http://surimi-datagui-datahub-gms-1:8080
Emitting metadata to DataHub: urn:li:dataset:(urn:li:dataPlatform:hive,default.test,PROD)
Emitted dataset properties for urn:li:dataset:...
Emitted schema metadata with 5 columns
Emitted 4 tags
Emitted lineage with 2 upstream datasets
✓ Successfully emitted metadata to DataHub: urn:li:dataset:...
Ingested metadata for 1 datasets to DataHub
```

### 2. View in DataHub UI

1. **Open DataHub**: http://localhost:9002
2. **Login**: `datahub` / `datahub`
3. **Navigate**: Datasets → Filter by Platform: "Hive"
4. **Search**: Look for your table name

**What you should see**:
- Dataset name (e.g., `default.test`)
- Description from README or title
- Full schema with column types and descriptions
- Tags: `surimi`, `airflow-ingestion`, `parquet`, `readme-documented`
- Custom properties: source_file, row_count, parquet_path, etc.
- **Lineage Tab**: Visual graph showing CSV → Parquet → Hive

### 3. Test with Sample Data

**Upload CSV to MinIO**:
```bash
# Via MinIO Web UI: http://localhost:9001
# Login: minioadmin/minioadmin
# Bucket: raw
# Upload: test.csv

# Or via CLI
docker exec minio mc cp test.csv myminio/raw/test/test.csv
```

**Trigger DAG**:
```bash
# Via Airflow UI: http://localhost:8083
# Or via CLI
docker exec airflow-scheduler airflow dags trigger comprehensive_csv_ingestion
```

**Monitor Progress**:
- Watch DAG run in Airflow UI
- Check DataHub UI after completion (~5-10 minutes for full pipeline)

---

## Lineage Visualization in DataHub

### Example Lineage Graph

For a dataset `default.fish_landings` created from `fisheries/fao_landings.csv`:

**DataHub Lineage Tab Shows**:

```
┌─────────────────────────────────────────────────────┐
│  📄 fisheries/fao_landings.csv                      │
│  Platform: S3 (MinIO)                               │
│  Source: raw bucket                                 │
│  Actor: airflow                                     │
└─────────────┬───────────────────────────────────────┘
              │
              │ Transformed by Airflow
              ↓
┌─────────────────────────────────────────────────────┐
│  📦 default/fish_landings/data_20251213.parquet     │
│  Platform: S3 (MinIO)                               │
│  Bucket: staging                                    │
│  Actor: airflow                                     │
└─────────────┬───────────────────────────────────────┘
              │
              │ Transformed by Airflow
              ↓
┌─────────────────────────────────────────────────────┐
│  🗄️ default.fish_landings                           │
│  Platform: Hive                                     │
│  Format: Parquet (external table)                  │
│  Rows: 1,234                                        │
└─────────────────────────────────────────────────────┘
```

---

### Airflow DAG (comprehensive_csv_ingestion)

**Metadata Emitted**:
- ✅ Dataset properties
- ✅ Schema metadata
- ✅ Tags (surimi, airflow-ingestion, parquet, readme-documented)
- ✅ **Full lineage** (CSV → Parquet → Hive)

**Use Case**: Scheduled, batch ingestion with Parquet conversion

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│            Airflow DAG: comprehensive_csv_ingestion          │
│                                                              │
│  ┌────────────────────────────────────────────────────┐    │
│  │  Task 7: ingest_metadata_to_datahub                │    │
│  │  - Receives processed_metadata from Task 6         │    │
│  │  - Initializes DataHub REST emitter                │    │
│  │  - Emits 4 aspects per dataset:                    │    │
│  │    1. Dataset Properties                           │    │
│  │    2. Schema Metadata                              │    │
│  │    3. Global Tags                                  │    │
│  │    4. Upstream Lineage (CSV → Parquet → Hive)      │    │
│  └────────────────┬───────────────────────────────────┘    │
│                   │                                         │
└───────────────────┼──────────────────────────────────────────┘
                    │
                    │ HTTP POST (Metadata Change Proposal)
                    ↓
┌─────────────────────────────────────────────────────────────┐
│             DataHub GMS (Port 8090)                          │
│                                                              │
│  - Receives metadata via REST API                           │
│  - Validates and stores in backends                         │
│  - Indexes in Elasticsearch for search                      │
│  - Stores lineage graph in Neo4j                            │
└─────────────────────────────────────────────────────────────┘
                    │
                    │ reads from
                    ↓
┌─────────────────────────────────────────────────────────────┐
│          DataHub Frontend UI (Port 9002)                     │
│                                                              │
│  - Browse datasets, view lineage graphs                     │
│  - Search tables, columns, descriptions                     │
│  - Filter by platform, domain, tags                         │
└─────────────────────────────────────────────────────────────┘
```

---

## Troubleshooting

### 1. Task Fails with "DataHub SDK not available"

**Symptom**:
```
ERROR - DataHub SDK not available: No module named 'datahub'
WARNING - Skipping DataHub metadata emission
```

**Solution**:
```bash
# Rebuild Airflow images
docker-compose build airflow-init airflow-scheduler airflow-webserver

# Restart services
docker-compose up -d airflow-init airflow-scheduler airflow-webserver
```

### 2. Task Succeeds but Metadata Not in DataHub

**Possible causes**:
1. DataHub GMS not running
2. Wrong `DATAHUB_GMS_URL` configuration
3. Elasticsearch indexing lag (wait 1-2 minutes)

**Solution**:
```bash
# Check DataHub GMS status
docker ps | grep datahub-gms

# Check GMS logs
docker logs surimi-datagui-datahub-gms-1 --tail 50

# Verify environment variable
docker exec airflow-scheduler printenv | grep DATAHUB
```

### 3. Lineage Not Showing in DataHub UI

**Possible causes**:
1. Neo4j not running (stores lineage graph)
2. Lineage feature disabled in DataHub

**Solution**:
```bash
# Check Neo4j status
docker ps | grep neo4j

# Check Neo4j logs
docker logs surimi-datagui-neo4j-1 --tail 50

# Force lineage reindex
docker exec surimi-datagui-datahub-gms-1 curl -X POST \
  http://localhost:8080/operations?action=reindex
```

### 4. Task Logs Show Connection Refused

**Symptom**:
```
Error in DataHub emission: Connection refused
```

**Solution**:
- Verify `DATAHUB_GMS_URL` points to correct container name
- Ensure DataHub GMS is running and healthy
- Check network connectivity between Airflow and DataHub containers

---

## Benefits of Airflow DataHub Integration

### ✅ Complete Data Lineage
- Full traceability from source CSV to final Hive table
- Visualize transformation steps in DataHub UI
- Track data flow across storage layers

### ✅ Enhanced Discoverability
- Search datasets by name, column, description, or tag
- Filter by pipeline (airflow-ingestion vs. auto-ingested)
- Browse Parquet-backed datasets separately

### ✅ Automated Documentation
- Schema automatically documented from README files
- Custom properties track ingestion metadata
- Tags identify data sources and formats

### ✅ Quality & Governance
- Track which files were processed when
- Monitor ingestion pipeline success rates
- Identify data owners and stewards

---

## Next Steps

### Recommended Enhancements

1. **Add Domain Assignment**
   - Organize datasets by business domain (e.g., "Fisheries", "Healthcare")
   - Requires: Domain configuration in DataHub

2. **Glossary Terms**
   - Link columns to business glossary terms
   - Requires: Glossary setup in DataHub UI

3. **Data Quality Metadata**
   - Emit data quality metrics (null %, completeness, etc.)
   - Requires: Data profiling in Airflow DAG

4. **Ownership Automation**
   - Assign dataset owners from README or metadata
   - Use `owner` parameter in DataHub emission

5. **Alerts & Notifications**
   - Configure DataHub alerts for schema changes
   - Set up Slack/email notifications

---

## Summary

The Airflow DataHub SDK integration is **fully implemented and operational**. The comprehensive CSV ingestion DAG now automatically:

1. ✅ Emits complete dataset metadata to DataHub
2. ✅ Publishes full schema with column types and descriptions
3. ✅ Tags datasets for easy filtering and discovery
4. ✅ **Tracks complete lineage**: CSV → Parquet → Hive
5. ✅ Handles errors gracefully (non-fatal)
6. ✅ Provides rich custom properties for tracking

**Key Differentiator**: Unlike the enhanced monitor (which only tracks CSV sources), the Airflow DAG tracks the **complete data transformation pipeline** including Parquet conversion and Hive table creation.

**Access Points**:
- **Airflow UI**: http://localhost:8083 (airflow/airflow)
- **DataHub UI**: http://localhost:9002 (datahub/datahub)
- **DAG**: `comprehensive_csv_ingestion` (runs hourly)

---

**Implementation Date**: 2025-12-13
**Status**: ✅ Production Ready
**Version**: SURIMI DataLab v1.0 + Airflow DataHub SDK Integration
**Lineage**: ✅ Full Support (CSV → Parquet → Hive)
