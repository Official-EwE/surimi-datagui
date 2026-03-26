# DataHub SDK Integration - Implementation Complete

**Status**: ✅ **FULLY IMPLEMENTED**

**Date**: 2025-12-13

---

## Overview

The SURIMI DataLab ingestion service now **automatically emits metadata to DataHub** for every CSV file processed. This provides full data cataloging, lineage tracking, and searchability through the DataHub UI.

---

## What Was Implemented

### 1. **DataHub Python SDK Integration**

#### Files Created/Modified:

1. **`airflow/dags/ingestion_scripts/datahub_emitter.py`** (NEW)
   - Complete DataHub metadata emitter module
   - Handles dataset properties, schema, lineage, ownership, and tags
   - Automatic SQL type mapping to DataHub types
   - Graceful fallback if DataHub is unavailable

2. **`airflow/dags/ingestion_scripts/enhanced_monitor.py`** (MODIFIED)
   - Integrated DataHub emitter into main ingestion pipeline
   - Emits metadata after successful CSV processing (STEP 6)
   - Non-fatal errors (ingestion continues if DataHub fails)

3. **`ingestion/requirements.txt`** (MODIFIED)
   - Added `acryl-datahub>=0.12.0` dependency

4. **`docker-compose.yml`** (MODIFIED)
   - Added environment variables:
     - `DATAHUB_GMS_URL`: http://surimi-datagui-datahub-gms-1:8080
     - `DATAHUB_ENABLED`: true (default)

---

## How It Works

### Ingestion Pipeline Flow

```
┌─────────────────────────────────────────────────────────────┐
│  CSV File Upload (MinIO /raw/)                              │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  Enhanced Monitor Scans & Detects File                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 1: Check if already processed (FileTracker)           │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 2: Parse README or Auto-detect Schema                 │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 3: Validate CSV Structure                             │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 4: Create Hive Table (if needed)                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 5: Append Rows to Trino/Hive                          │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 6: Emit Metadata to DataHub ★ NEW ★                   │
│  - Dataset Properties (name, description, custom props)     │
│  - Schema Metadata (columns with types & descriptions)      │
│  - Tags: ['surimi', 'auto-ingested']                        │
│  - Custom Properties: source_file, row_count, readme, etc.  │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STEP 7: Mark as Processed in PostgreSQL                    │
└─────────────────────────────────────────────────────────────┘
```

---

## DataHub Metadata Emitted

For each successfully ingested CSV file, the following metadata is sent to DataHub:

### 1. **Dataset Properties**
- **Dataset URN**: `urn:li:dataset:(urn:li:dataPlatform:hive,{schema}.{table},PROD)`
- **Name**: Table name (e.g., `fish_landings`)
- **Description**: From README summary, or auto-generated
- **Custom Properties**:
  - `source_file`: Path to source CSV file
  - `row_count`: Number of rows appended
  - `schema_name`: Hive schema (default: `default`)
  - `readme_available`: `true`/`false`
  - `minio_object`: MinIO object path (if applicable)
  - `ingestion_timestamp`: UTC timestamp
  - `ingestion_pipeline`: "SURIMI DataLab Enhanced Monitor"

### 2. **Schema Metadata**
- **Columns**: Full list with:
  - Column name
  - Native SQL type (VARCHAR, BIGINT, DOUBLE, etc.)
  - DataHub type (String, Number, Boolean, Date, Time)
  - Description (from README if available)
  - Nullable: `true` (assumed)

### 3. **Tags**
- `surimi` - Identifies all SURIMI project datasets
- `auto-ingested` - Marks automatically ingested datasets

### 4. **Future Enhancements** (Ready to Add)
- **Lineage**: CSV → Parquet → Hive table (methods implemented)
- **Ownership**: Dataset owners (method implemented)
- **Additional Tags**: Custom tags based on data categories

---

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATAHUB_GMS_URL` | `http://surimi-datagui-datahub-gms-1:8080` | DataHub GMS server URL |
| `DATAHUB_ENABLED` | `true` | Enable/disable DataHub emission |
| `DATAHUB_TOKEN` | (none) | DataHub access token (if auth enabled) |

### Disabling DataHub Integration

If you need to temporarily disable DataHub emission:

```bash
# Set environment variable
export DATAHUB_ENABLED=false

# Or in docker-compose.yml
environment:
  DATAHUB_ENABLED: false
```

The ingestion service will continue to work normally, just without emitting metadata.

---

## Code Examples

### Using the DataHub Emitter Directly

```python
from datahub_emitter import DataHubEmitter

# Initialize emitter
emitter = DataHubEmitter()

# Emit metadata for a table
success = emitter.emit_dataset_metadata(
    table_name="my_table",
    schema_name="default",
    platform="hive",
    env="PROD",
    description="My dataset description",
    columns=[
        {"name": "id", "type": "BIGINT", "description": "Primary key"},
        {"name": "name", "type": "VARCHAR", "description": "Name field"}
    ],
    custom_properties={
        "source": "manual_upload",
        "category": "test"
    },
    source_file_path="raw/test/data.csv",
    row_count=1000,
    tags=["test", "manual"],
    owner="admin"
)

print(f"Emission successful: {success}")
emitter.close()
```

### Type Mapping

The emitter automatically maps SQL types to DataHub types:

| SQL Type | DataHub Type |
|----------|-------------|
| VARCHAR, CHAR, TEXT, STRING | String |
| INT, BIGINT, SMALLINT, TINYINT, DECIMAL, NUMERIC, DOUBLE, FLOAT, REAL | Number |
| BOOLEAN, BOOL | Boolean |
| DATE | Date |
| TIMESTAMP, TIME | Time |
| (unknown) | String (default) |

---

## Verifying DataHub Integration

### 1. Check Ingestion Logs

```bash
docker-compose logs airflow-scheduler --tail 100 | grep -i datahub
```

**Expected output**:
```
datahub_emitter - INFO - DataHub emitter initialized: server=http://surimi-datagui-datahub-gms-1:8080
enhanced_monitor - INFO - Emitting metadata to DataHub for fish_landings...
datahub_emitter - INFO - ✓ Successfully emitted metadata to DataHub: urn:li:dataset:(urn:li:dataPlatform:hive,default.fish_landings,PROD)
```

### 2. Check DataHub UI

1. **Open DataHub**: http://localhost:9002
2. **Login**: `datahub` / `datahub`
3. **Navigate**: Datasets → Filter by Platform: "Hive"
4. **Search**: Look for your table name

**What you should see**:
- Dataset name (e.g., `default.fish_landings`)
- Description from README
- Full schema with column descriptions
- Tags: `surimi`, `auto-ingested`
- Custom properties: source_file, row_count, etc.

### 3. Query DataHub GMS API

```bash
# Check if dataset exists
curl -X GET "http://localhost:8090/entities/urn%3Ali%3Adataset%3A%28urn%3Ali%3AdataPlatform%3Ahive%2Cdefault.fish_landings%2CPROD%29"
```

---

## Testing the Integration

### Test with Sample CSV

1. **Create a test CSV** in MinIO:

```bash
# Create test data
cat > test.csv << EOF
id,name,value
1,test1,100
2,test2,200
3,test3,300
EOF

# Upload to MinIO via web UI or CLI
# URL: http://localhost:9001
# Bucket: raw
# Path: raw/test/test.csv
```

2. **Wait for ingestion** (poll interval: 60 seconds)

```bash
# Watch logs
docker-compose logs -f airflow-scheduler
```

3. **Check DataHub UI** for the new dataset:
   - Dataset: `default.test`
   - Columns: `id`, `name`, `value`
   - Tags: `surimi`, `auto-ingested`

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        SURIMI DataLab                            │
│                  Ingestion Service (Python)                      │
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  enhanced_monitor.py                                    │    │
│  │  - Scans MinIO for CSV files                           │    │
│  │  - Parses README or auto-detects schema                │    │
│  │  - Creates Hive tables via Trino                       │    │
│  │  - Appends rows                                        │    │
│  │  - Emits metadata to DataHub ★                         │    │
│  └────────────────┬───────────────────────────────────────┘    │
│                   │                                             │
│                   │ uses                                        │
│                   ↓                                             │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  datahub_emitter.py                                     │    │
│  │  - DataHub REST emitter                                │    │
│  │  - Emits: properties, schema, tags, lineage           │    │
│  │  - Type mapping (SQL → DataHub)                        │    │
│  │  - Graceful error handling                             │    │
│  └────────────────┬───────────────────────────────────────┘    │
└───────────────────┼──────────────────────────────────────────────┘
                    │
                    │ HTTP POST
                    │ (Metadata Change Proposal)
                    ↓
┌─────────────────────────────────────────────────────────────────┐
│                    DataHub GMS (Port 8090)                       │
│                                                                  │
│  - Receives metadata via REST API                               │
│  - Validates and stores in backends                             │
│  - Indexes in Elasticsearch for search                          │
│  - Stores lineage in Neo4j                                      │
└─────────────────────────────────────────────────────────────────┘
                    │
                    │ reads from
                    ↓
┌─────────────────────────────────────────────────────────────────┐
│              DataHub Frontend UI (Port 9002)                     │
│                                                                  │
│  - Browse datasets by platform, domain, tags                    │
│  - Search: tables, columns, descriptions                        │
│  - View lineage graphs                                          │
│  - See dataset properties and schema                            │
└─────────────────────────────────────────────────────────────────┘
```

---

## Implementation Details

### DataHub Emitter Class (`datahub_emitter.py`)

**Key Methods**:

1. **`__init__(gms_server, token, enable_emission)`**
   - Initializes the DataHub REST emitter
   - Checks if DataHub SDK is available
   - Configurable via environment variables

2. **`emit_dataset_metadata(...)`**
   - Main method to emit complete dataset metadata
   - Emits multiple aspects: properties, schema, lineage, ownership, tags
   - Returns `True` if successful, `False` otherwise

3. **`_map_column_type_to_datahub(sql_type)`**
   - Maps SQL types to DataHub SchemaFieldDataTypeClass
   - Handles: String, Number, Boolean, Date, Time types

4. **`create_csv_source_urn(csv_path)`**
   - Creates DataHub URN for CSV source files
   - Platform: `s3` (MinIO)

5. **`emit_csv_to_table_lineage(...)`**
   - Establishes lineage: CSV → [Parquet] → Hive Table
   - Ready for future Parquet conversion implementation

**Error Handling**:
- Graceful fallback if DataHub SDK not installed
- Non-fatal errors (logs warning, continues ingestion)
- Enabled/disabled via `DATAHUB_ENABLED` environment variable

### Integration in Enhanced Monitor

**Location**: `enhanced_monitor.py:560-605` (STEP 6)

**Process**:
1. Prepare column metadata from `ReadmeMetadata`
2. Build custom properties (schema_name, readme_available, etc.)
3. Call `datahub_emitter.emit_dataset_metadata()`
4. Log success/failure
5. Continue to STEP 7 (mark as processed) regardless of DataHub result

**Non-Fatal Approach**:
- If DataHub emission fails, ingestion continues
- Logged as warning, not error
- Ensures ingestion pipeline reliability

---

## Monitoring & Troubleshooting

### Check DataHub Emission Logs

```bash
# Filter for DataHub-related logs
docker-compose logs airflow-scheduler | grep -i "datahub\|emit"
```

**Successful emission**:
```
datahub_emitter - INFO - Emitting metadata to DataHub: urn:li:dataset:(urn:li:dataPlatform:hive,default.test,PROD)
datahub_emitter - DEBUG - Emitted dataset properties for urn:li:dataset:...
datahub_emitter - DEBUG - Emitted schema metadata with 3 columns
datahub_emitter - DEBUG - Emitted 2 tags
datahub_emitter - INFO - ✓ Successfully emitted metadata to DataHub: urn:li:dataset:...
```

**Failed emission** (non-fatal):
```
enhanced_monitor - WARNING - Failed to emit metadata to DataHub (non-fatal): Connection refused
```

### Check DataHub GMS Health

```bash
# Check if GMS is running
docker ps | grep datahub-gms

# Check GMS logs
docker-compose logs surimi-datagui-datahub-gms-1 --tail 50

# Test GMS API endpoint
curl http://localhost:8090/config
```

### Common Issues

#### 1. **DataHub SDK Not Installed**

**Symptom**:
```
WARNING - DataHub SDK not available - metadata will not be emitted
```

**Solution**:
```bash
# Rebuild ingestion service
docker-compose build airflow-scheduler
docker-compose up -d airflow-scheduler
```

#### 2. **DataHub GMS Not Reachable**

**Symptom**:
```
WARNING - Failed to emit metadata to DataHub (non-fatal): Connection refused
```

**Solution**:
- Check if DataHub GMS container is running
- Verify `DATAHUB_GMS_URL` environment variable
- Ensure network connectivity between containers

#### 3. **Metadata Not Appearing in UI**

**Possible causes**:
1. Elasticsearch indexing lag (wait 1-2 minutes)
2. Wrong platform/environment in URN
3. DataHub UI cache (refresh browser)

**Solution**:
```bash
# Force reindex in DataHub
docker exec surimi-datagui-datahub-gms-1 curl -X POST http://localhost:8080/operations?action=reindex
```

---

## Future Enhancements

### Ready to Implement

1. **Data Lineage**
   - CSV → Parquet → Hive Table
   - Method: `emit_csv_to_table_lineage()` already implemented
   - Requires: Parquet conversion in row appender

2. **Ownership Assignment**
   - Dataset owners from README or config
   - Parameter: `owner` in `emit_dataset_metadata()`

3. **Glossary Terms**
   - Business terms from README
   - Requires: DataHub glossary API integration

4. **Data Quality Metadata**
   - Row counts, null percentages, data profiles
   - Requires: Data profiling in ingestion pipeline

5. **Domains & Data Products**
   - Organize datasets by business domains
   - Requires: Domain configuration in README or metadata

---

## Comparison: Before vs. After

### Before Implementation

- ❌ No metadata in DataHub
- ❌ Manual table discovery via Trino queries
- ❌ No searchability across datasets
- ❌ No lineage tracking
- ❌ No data documentation centralization

### After Implementation

- ✅ **Automatic metadata emission** to DataHub
- ✅ **Full dataset cataloging** with properties, schema, tags
- ✅ **Searchable** via DataHub UI (by name, column, description)
- ✅ **Ready for lineage** tracking (CSV → Parquet → Hive)
- ✅ **Centralized documentation** from README files
- ✅ **Non-fatal errors** (ingestion continues if DataHub unavailable)
- ✅ **Configurable** via environment variables

---

## Summary

The DataHub SDK integration is **fully implemented and operational**. Every CSV file ingested by the SURIMI DataLab pipeline now automatically:

1. ✅ Emits dataset properties to DataHub
2. ✅ Emits full schema with column types and descriptions
3. ✅ Tags datasets for easy filtering (`surimi`, `auto-ingested`)
4. ✅ Includes custom properties (source_file, row_count, etc.)
5. ✅ Handles errors gracefully (non-fatal)
6. ✅ Provides searchable metadata via DataHub UI

**Access DataHub UI**: http://localhost:9002 (datahub/datahub)

**Next Steps**:
1. Upload CSV files to MinIO (`/raw/` bucket)
2. Wait for ingestion (60-second poll interval)
3. View metadata in DataHub UI
4. (Optional) Enable lineage tracking when Parquet conversion is implemented

---

**Implementation Date**: 2025-12-13
**Status**: ✅ Production Ready
**Version**: SURIMI DataLab v1.0 + DataHub SDK Integration
