# Changelog: README File Movement Fix

## Issue
README files were not being moved along with CSV files through the ingestion pipeline buckets (raw → staging → processed).

## Changes Made

### 1. Updated `move_to_staging` Task
**File:** `airflow/dags/comprehensive_csv_ingestion_dag.py` (lines 395-481)

**Changes:**
- Now moves README files from `raw/` to `staging/` along with CSV files
- Tracks README staging path in metadata (`readme_staging_path`)
- Logs separate counts for CSV and README files moved

**Before:**
```python
# Only moved CSV files
minio_client.copy_object('staging', object_name, source)
minio_client.remove_object('raw', object_name)
```

**After:**
```python
# Moves CSV file
minio_client.copy_object('staging', object_name, source)
minio_client.remove_object('raw', object_name)

# Also moves README file if present
if readme_path:
    minio_client.copy_object('staging', readme_path, readme_source)
    minio_client.remove_object('raw', readme_path)
```

---

### 2. Updated `move_to_processed` Task
**File:** `airflow/dags/comprehensive_csv_ingestion_dag.py` (lines 1156-1241)

**Changes:**
- Now moves README files from `staging/` to `processed/` along with CSV files
- Preserves README files in processed bucket for historical reference
- Logs separate counts for CSV and README files moved

**Before:**
```python
# Only moved CSV files
minio_client.copy_object('processed', object_name, source)
minio_client.remove_object('staging', object_name)
```

**After:**
```python
# Moves CSV file
minio_client.copy_object('processed', object_name, source)
minio_client.remove_object('staging', object_name)

# Also moves README file if present in staging
if readme_staging_path:
    minio_client.copy_object('processed', readme_staging_path, readme_source)
    minio_client.remove_object('staging', readme_staging_path)
```

---

## File Flow

### Complete Pipeline (Single Bucket Architecture)
```
┌─────────────────────┐
│  bucket/raw/        │  Upload: CSV + README
│  (inbox)            │
└──────┬──────────────┘
       │
       │ Task: move_to_staging
       │ • Validates CSV against README schema
       │ • Moves both CSV and README within same bucket
       ▼
┌─────────────────────┐
│  bucket/staging/    │  Storage:
│  (active)           │  • Original CSV + README (same folder structure)
└──────┬──────────────┘
       │
       │ Task: convert_to_parquet
       │ • Reads CSV, converts to Parquet
       │ • MERGE/UPSERT with existing Parquet files
       ▼
┌─────────────────────┐
│  bucket/hive/       │  Parquet tables (schema/table/ structure)
└──────┬──────────────┘
       │
       │ Task: create_hive_tables
       │ • Creates Hive external tables pointing to Parquet
       │
       │ Task: move_to_processed
       │ • Archives original CSV and README within same bucket
       ▼
┌─────────────────────┐
│ bucket/processed/   │  Archive: Original CSV + README
│ (archive)           │  (for audit trail and re-processing)
└─────────────────────┘
```

**Note:** All folders (`raw/`, `staging/`, `hive/`, `processed/`) reside within a single configurable MinIO bucket.
The bucket name is set via the `MINIO_BUCKET` environment variable (default: `data`).

---

## Metadata Tracking

New metadata fields added to track README movement:

```python
metadata = {
    'object_name': 'raw/surimi-dataset-7/test.csv',         # ← In raw/ folder
    'staging_path': 'staging/surimi-dataset-7/test.csv',    # ← In staging/ folder
    'readme_path': 'raw/surimi-dataset-7/README.txt',       # ← In raw/ folder
    'readme_local_path': '/tmp/airflow_csv/.../README.txt', # ← Downloaded temp file
    'readme_staging_path': 'staging/surimi-dataset-7/README.txt',  # ← In staging/ folder
    # ... other fields
}
```

---

## Example Log Output

### move_to_staging Task:
```
[INFO] Moved CSV to staging: surimi-dataset-7/test.csv
[INFO] Moved README to staging: surimi-dataset-7/README.txt
[INFO] Moved 1 CSV files and 1 README files to staging
```

### move_to_processed Task:
```
[INFO] Moved CSV to processed: surimi-dataset-7/test.csv
[INFO] Moved README to processed: surimi-dataset-7/README.txt
[INFO] Moved 1 CSV files and 1 README files to processed bucket
```

---

## Benefits

1. **Complete Audit Trail**: README files preserved alongside CSV files in processed bucket
2. **Re-processing Capability**: Can re-run ingestion with original README if needed
3. **Documentation**: README always available with corresponding data files
4. **Lineage**: Clear tracking of which README was used for schema validation

---

## Testing

To verify README files are moved correctly:

```bash
# 1. Upload CSV + README to bucket/raw/ folder
# (via MinIO console or mc client)

# 2. Trigger DAG
docker exec airflow-scheduler airflow dags trigger comprehensive_csv_ingestion

# 3. Check logs
docker-compose logs airflow-scheduler | grep "README"

# Expected output:
# [INFO] Downloaded README to: /tmp/airflow_csv_xyz/surimi-dataset-7_README.txt
# [INFO] Parsing README for schema...
# [INFO] Moved README to staging: staging/surimi-dataset-7/README.txt
# [INFO] Moved README to processed: processed/surimi-dataset-7/README.txt

# 4. Verify bucket contents via MinIO console (in single bucket)
# - raw/: should be empty
# - staging/: should have original CSV + README (temporary)
# - hive/: should have Parquet files (permanent)
# - processed/: should have original CSV + README
```

---

## Error Handling

README file movement failures are **non-blocking**:

- If README move fails, CSV processing continues
- Warnings logged but pipeline doesn't fail
- This ensures data ingestion succeeds even if README handling has issues

```python
except Exception as readme_error:
    logger.warning(f"Failed to move README {readme_path}: {readme_error}")
    metadata['readme_staging_path'] = None
```

---

## Related Changes

This fix complements the MERGE/UPSERT mode implementation:

- **MERGE mode**: Uses primary keys from README to deduplicate data
- **README preservation**: Ensures schema documentation always available
- **Audit trail**: Original files + README kept in processed bucket

See `INGESTION_MODES.md` for full documentation.
