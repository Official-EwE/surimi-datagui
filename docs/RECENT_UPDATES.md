# Recent Updates Summary

This document summarizes the major changes and improvements made to the SURIMI DataLab ingestion pipeline.

## Version 2.1 (December 2025)

### 1. Dedicated Hive Storage Folder

**Problem:** Parquet files were mixed with temporary CSV files in the `staging/` folder, creating confusion.

**Solution:** Separated Parquet storage into dedicated `hive/` folder.

**Changes:**
- Added `HIVE_PREFIX=hive/` environment variable
- Parquet files now stored in `bucket/hive/schema/table/`
- Clean separation: CSV (temporary) vs Parquet (permanent, queryable)
- Updated all documentation to reflect new structure

**Benefits:**
- Clear organizational separation
- All queryable data under one root (`hive/`)
- Easier to manage retention policies
- Intuitive structure mirrors Hive namespace

**File:** `airflow/dags/comprehensive_csv_ingestion_dag.py` (lines 529-543, 573-575, 708-735, 826-837)

---

### 2. Intelligent Schema Naming

**Problem:** All tables were created in the generic "default" schema, making organization difficult.

**Solution:** Automatic schema extraction from folder structure.

**Schema Mapping:**
- **Two-level folders:** `raw/fisheries/catches/` → Schema: `fisheries`, Table: `catches`
- **Single-level folders:** `raw/eu-catches/` → Schema: `tables` (or `HIVE_DEFAULT_SCHEMA`)
- **No folders:** Uses `HIVE_DEFAULT_SCHEMA` value

**Changes:**
- Added `HIVE_DEFAULT_SCHEMA=tables` environment variable
- Automatic folder path analysis in `process_csv_files()`
- Schema name extraction with configurable fallback

**Benefits:**
- Organized Hive namespaces by domain
- No more generic "default" schema
- Flexible: supports both simple and multi-domain setups
- Backward compatible

**File:** `airflow/dags/comprehensive_csv_ingestion_dag.py` (lines 356-378)

**Documentation:** [SCHEMA_NAMING.md](SCHEMA_NAMING.md)

---

## Version 2.0 (December 2025)

### 3. Single Bucket Architecture

**Problem:** Multi-bucket setup (raw, staging, processed) was inflexible for production where bucket names vary.

**Solution:** Refactored to single bucket with folder prefixes.

**Before:**
```
s3://raw/dataset/file.csv
s3://staging/dataset/file.csv
s3://processed/dataset/file.csv
```

**After:**
```
s3://data/raw/dataset/file.csv
s3://data/staging/dataset/file.csv
s3://data/hive/schema/table/data.parquet
s3://data/processed/dataset/file.csv
```

**New Environment Variables:**
- `MINIO_BUCKET=data` - Configurable bucket name
- `RAW_PREFIX=raw/` - Upload location
- `STAGING_PREFIX=staging/` - Temporary CSV storage
- `PROCESSED_PREFIX=processed/` - Archival
- `HIVE_PREFIX=hive/` - Parquet storage

**Benefits:**
- Production flexibility (bucket name configurable)
- Simplified setup (one bucket instead of three)
- Easier access control (folder-based policies)
- Cost savings (some providers charge per bucket)

**Files Modified:** All DAG functions updated

**Documentation:** [SINGLE_BUCKET_REFACTORING.md](SINGLE_BUCKET_REFACTORING.md)

---

## Version 1.5 (December 2025)

### 4. MERGE/UPSERT Mode with Primary Keys

**Problem:** APPEND mode created duplicate records when re-ingesting data.

**Solution:** Implemented intelligent MERGE/UPSERT with primary key detection.

**Ingestion Modes:**
1. **MERGE** (default) - Deduplicates based on primary keys
2. **REPLACE** - Full table refresh
3. **APPEND** - No deduplication (for time-series data)

**Primary Key Detection Strategies:**
1. Explicit "Primary Key:" section in README
2. Columns marked with ★ or (PK) in schema
3. Auto-detection from common patterns (`id`, `*_id`, `*_code`)
4. Composite key inference (`country`, `year`, `quarter`)

**Example:**
```
Existing: country=Greece, year=2020, catch=100
New:      country=Greece, year=2020, catch=150
Result:   country=Greece, year=2020, catch=150  (updated)
```

**Configuration:**
```yaml
INGESTION_MODE: merge  # merge|replace|append
```

**Files Modified:**
- `airflow/dags/comprehensive_csv_ingestion_dag.py` (convert_to_parquet function)
- `airflow/dags/ingestion_scripts/readme_parser.py` (_extract_primary_keys method)

**Documentation:** [INGESTION_MODES.md](INGESTION_MODES.md)

---

## Version 1.4 (December 2025)

### 5. README File Movement

**Problem:** README files were not moving through the pipeline with CSV files.

**Solution:** Enhanced pipeline to move README files alongside CSV files.

**Flow:**
```
raw/dataset/README.txt
  → staging/dataset/README.txt
  → processed/dataset/README.txt
```

**Benefits:**
- Complete audit trail
- Re-processing capability with original README
- Documentation always available with data
- Clear lineage tracking

**Files Modified:**
- `airflow/dags/comprehensive_csv_ingestion_dag.py`
  - `move_to_staging()` - Moves README to staging
  - `move_to_processed()` - Archives README

**Documentation:** [CHANGELOG_README_MOVEMENT.md](CHANGELOG_README_MOVEMENT.md)

---

### 6. Enhanced README Parser

**Problem:** README parser only supported dash format, not numbered lists.

**Solution:** Added support for numbered list format used by EU DCF datasets.

**Supported Formats:**

**Dash format:**
```
Schema
------
- column_name (TYPE): Description
- another_column (VARCHAR): Description
```

**Numbered format:**
```
Schema
------
1. COLUMN_NAME: Description text; missing values not allowed.
2. ANOTHER_COLUMN: Four digits (e.g. 2019).
```

**Features:**
- Type inference from description text
- Primary key detection with 4 strategies
- Flexible section header matching

**File Modified:** `airflow/dags/ingestion_scripts/readme_parser.py`

---

## Documentation Improvements

### New Documentation Files

1. **[DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)** - Complete roadmap to all documentation
2. **[SCHEMA_NAMING.md](SCHEMA_NAMING.md)** - Schema naming convention guide
3. **[SINGLE_BUCKET_REFACTORING.md](SINGLE_BUCKET_REFACTORING.md)** - Migration guide
4. **[INGESTION_MODES.md](INGESTION_MODES.md)** - Complete ingestion modes reference
5. **[CHANGELOG_README_MOVEMENT.md](CHANGELOG_README_MOVEMENT.md)** - README handling changelog

### Updated Documentation

1. **[README.md](README.md)**
   - Updated architecture diagram
   - Added new documentation links
   - Updated feature list
   - Added hive folder to setup

2. **All Ingestion Docs**
   - Consistent environment variable documentation
   - Clear folder structure diagrams
   - Comprehensive examples
   - Troubleshooting sections

---

## Environment Variables Reference

### Complete List (Airflow)

```yaml
# MinIO Configuration
MINIO_ENDPOINT: minio:9000
MINIO_ACCESS_KEY: minioadmin
MINIO_SECRET_KEY: minioadmin
MINIO_BUCKET: data                    # NEW in v2.0
RAW_PREFIX: raw/                      # NEW in v2.0
STAGING_PREFIX: staging/              # NEW in v2.0
PROCESSED_PREFIX: processed/          # NEW in v2.0
HIVE_PREFIX: hive/                    # NEW in v2.1

# Hive Schema Configuration
HIVE_DEFAULT_SCHEMA: tables           # NEW in v2.1

# Ingestion Mode
INGESTION_MODE: merge                 # NEW in v1.5 (merge|replace|append)

# DataHub Integration
DATAHUB_ENABLED: true
DATAHUB_GMS_URL: http://datahub-gms:8080

# Trino Configuration
TRINO_HOST: trino
TRINO_PORT: 8080
TRINO_USER: admin

# PostgreSQL (Audit)
POSTGRES_HOST: postgres
POSTGRES_PORT: 5432
POSTGRES_DB: datahub
POSTGRES_USER: postgres
POSTGRES_PASSWORD: postgres
```

---

## Migration Guide

### From Version 1.x to 2.1

**Step 1: Update docker-compose.yml**

Add new environment variables to `airflow-scheduler` service:

```yaml
environment:
  MINIO_BUCKET: data
  RAW_PREFIX: raw/
  STAGING_PREFIX: staging/
  PROCESSED_PREFIX: processed/
  HIVE_PREFIX: hive/
  HIVE_DEFAULT_SCHEMA: tables  # or 'surimi' for project-specific
  INGESTION_MODE: merge
```

**Step 2: Create hive folder**

```bash
docker exec -it minio bash -c "mkdir -p /bucket_data/data/hive"
```

**Step 3: Restart Airflow**

```bash
docker-compose restart airflow-scheduler airflow-webserver
```

**Step 4: Verify configuration**

```bash
docker exec airflow-scheduler env | grep -E "(MINIO|HIVE|INGESTION)"
```

**Step 5: Re-process data (optional)**

If you want to migrate existing data to the new structure:

```bash
# Clear audit table to allow re-processing
docker exec postgres psql -U postgres -d datahub -c "TRUNCATE ingestion_audit;"

# Re-upload data to raw/ folder
# DAG will automatically:
# - Use MERGE mode for deduplication
# - Store Parquet in hive/schema/table/
# - Apply intelligent schema naming
```

---

## Testing Changes

### Test Single Bucket Architecture

```bash
# 1. Upload test file
mc cp test.csv minio/data/raw/test-dataset/test.csv
mc cp README.txt minio/data/raw/test-dataset/README.txt

# 2. Trigger DAG
docker exec airflow-scheduler airflow dags trigger comprehensive_csv_ingestion

# 3. Verify folder structure
mc ls minio/data/raw/         # Should be empty
mc ls minio/data/staging/     # Should have CSV+README (temporary)
mc ls minio/data/hive/        # Should have Parquet organized by schema
mc ls minio/data/processed/   # Should have archived CSV+README
```

### Test Schema Naming

```bash
# Single-level folder (uses HIVE_DEFAULT_SCHEMA)
Upload: raw/eu-catches/data.csv
Expected: hive.tables.eu_catches (if HIVE_DEFAULT_SCHEMA=tables)

# Two-level folder (schema from folder)
Upload: raw/fisheries/landings/data.csv
Expected: hive.fisheries.landings

# Verify in Trino
docker exec trino trino --execute "SHOW SCHEMAS FROM hive"
docker exec trino trino --execute "SHOW TABLES FROM hive.fisheries"
```

### Test MERGE Mode

```bash
# 1. Upload initial data with README containing primary keys
# README should have: "Primary Key: country, year, quarter"

# 2. Check initial row count
docker exec trino trino --execute \
  "SELECT COUNT(*) FROM hive.tables.eu_catches"

# 3. Modify and re-upload same file
# 4. Check logs for merge statistics
docker-compose logs airflow-scheduler | grep -A 10 "Merging new data"

# Expected log:
# [INFO] Merging new data (9 rows) with existing data (9 rows)
# [INFO] Using primary keys for merge: ['country', 'year', 'quarter']
# [INFO] After merge: 12 rows (6 duplicates removed)

# 5. Verify row count (should reflect merge, not append)
```

---

## Breaking Changes

### Version 2.1
- **New required env var:** `HIVE_PREFIX` (default: `hive/`)
- **Parquet location changed:** From `staging/schema/table/` to `hive/schema/table/`
- Existing Hive tables will need to be recreated or updated with new location

### Version 2.0
- **New required env vars:** `MINIO_BUCKET`, `RAW_PREFIX`, `STAGING_PREFIX`, `PROCESSED_PREFIX`
- File paths now include prefixes (e.g., `raw/dataset/file.csv` instead of `dataset/file.csv`)
- All MinIO operations updated to use single bucket

### Version 1.5
- **Default mode changed:** From `append` to `merge`
- Existing tables may have duplicates that will be deduplicated on next ingestion

---

## Performance Impact

### Storage
- **Before:** Parquet mixed with CSV in staging
- **After:** Separated storage allows different retention policies
- **Impact:** Neutral (same total storage)

### Query Performance
- **No change:** Trino still queries same Parquet files
- **Benefit:** Clearer organization may improve management

### Ingestion Performance
- **MERGE mode:** Slower than APPEND (reads existing data)
- **Benefit:** Prevents duplicate accumulation
- **Mitigation:** Use APPEND mode for time-series data where duplicates are impossible

---

## Known Issues & Limitations

1. **Large datasets in MERGE mode:** May run out of memory if dataset is too large to fit in memory
   - **Workaround:** Use REPLACE mode or implement partitioning

2. **Schema evolution:** Adding columns to existing tables not yet supported
   - **Workaround:** Drop and recreate table, or ALTER manually in Trino

3. **Hive schema creation:** Schemas must exist in Hive before creating tables
   - **Workaround:** DAG uses `CREATE TABLE IF NOT EXISTS` with schema prefix

---

## Future Enhancements

Planned improvements:

1. **Partition-based MERGE:** Merge only specific partitions (e.g., by year)
2. **Delta Lake integration:** ACID transactions for concurrent writes
3. **Column-level statistics:** Emit nulls, uniques, histograms to DataHub
4. **Schema evolution:** Automatic ALTER TABLE for new columns
5. **Data quality checks:** Validation rules in README
6. **Custom merge strategies:** User-defined merge logic

---

## Support

For questions or issues:

1. Check [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) for relevant guide
2. Review [INGESTION_MODES.md](INGESTION_MODES.md) troubleshooting section
3. Check DAG logs: `docker-compose logs -f airflow-scheduler`
4. Query audit table: `SELECT * FROM ingestion_audit WHERE status='failed'`

---

## Changelog Format

**Version X.Y**
- **X** = Major version (breaking changes)
- **Y** = Minor version (new features, backward compatible)

**Release History:**
- v2.1 (Dec 2025) - Dedicated Hive storage, intelligent schema naming
- v2.0 (Dec 2025) - Single bucket architecture
- v1.5 (Dec 2025) - MERGE/UPSERT mode
- v1.4 (Dec 2025) - README file movement
- v1.0 (Nov 2025) - Initial release
