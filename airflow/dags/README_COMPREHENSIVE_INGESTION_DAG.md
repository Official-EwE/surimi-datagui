# Comprehensive CSV Ingestion DAG

## Overview

This Airflow DAG replaces the `ingestion-service` daemon with a scheduled, orchestrated pipeline for CSV data ingestion. It provides better visibility, error handling, retry logic, and monitoring compared to the standalone service.

**DAG ID:** `comprehensive_csv_ingestion`

**Schedule:** Hourly (`@hourly`)

**Purpose:** Monitor MinIO raw bucket for new CSV files, validate them, convert to Parquet, create Hive tables, and upload metadata to DataHub.

---

## Pipeline Architecture

### Flow Diagram

```
┌─────────────────────┐
│ Scan Raw Bucket     │
│ (MinIO)             │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Filter Unprocessed  │
│ Files (PostgreSQL)  │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Process CSV Files   │
│ • Download          │
│ • Parse README      │
│ • Auto-detect Schema│
│ • Validate          │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Move to Staging     │
│ (MinIO)             │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Convert to Parquet  │
│ • Type conversion   │
│ • Compression       │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Create Hive Tables  │
│ (via Trino)         │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Ingest to DataHub   │
│ • Metadata          │
│ • Lineage           │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Refresh Superset    │
│ Datasets            │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Move to Processed   │
│ (MinIO)             │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Record Audit        │
│ (PostgreSQL)        │
└──────────┬──────────┘
           │
           v
┌─────────────────────┐
│ Cleanup Temp Files  │
└─────────────────────┘
```

---

## Tasks Description

### 1. `scan_raw_bucket`

**Purpose:** Scan MinIO `raw` bucket for CSV files and accompanying README files.

**Logic:**
- Lists all objects in the `raw` bucket recursively
- Identifies CSV files (`.csv` extension)
- Identifies README files (`README.txt`, `README.md`, `MANIFEST.txt`)
- Matches CSVs with READMEs in the same folder or parent folders
- Stores list in XCom for downstream tasks

**Output:** List of CSV files with metadata and README paths

---

### 2. `filter_unprocessed_files`

**Purpose:** Skip files that have already been successfully processed.

**Logic:**
- Queries PostgreSQL `ingestion_audit` table
- Checks if file path exists with `status = 'success'`
- Filters out already-processed files
- Passes unprocessed files to next task

**Output:** Filtered list of files to process

---

### 3. `process_csv_files`

**Purpose:** Main processing logic - download, parse schema, validate.

**Logic:**
1. Downloads CSV and README files from MinIO to temp directory
2. If README exists:
   - Parses README using `ReadmeParser`
   - Extracts table name, columns, types, descriptions
3. If no README:
   - Auto-detects schema using `CsvSchemaDetector`
   - Infers column types from CSV data
   - Generates table name from folder structure
4. Validates CSV structure using `CSVMatcher`
   - Checks for missing columns
   - Checks for extra columns
   - Calculates confidence score
5. Stores metadata in XCom

**Output:** List of processed metadata for each file

**Key Modules Used:**
- `readme_parser.ReadmeParser`
- `csv_schema_detector.CsvSchemaDetector`
- `csv_matcher.CSVMatcher`

---

### 4. `move_to_staging`

**Purpose:** Copy validated CSV files to staging bucket.

**Logic:**
- Copies CSV files from `raw` bucket to `staging` bucket
- Maintains original folder structure
- Ensures staging bucket exists

**Output:** Updated metadata with staging paths

---

### 5. `convert_to_parquet`

**Purpose:** Convert CSV files to Parquet format with proper type conversion.

**Logic:**
1. Reads CSV with encoding detection (UTF-8, Greek, Latin-1)
2. Applies type conversions based on schema:
   - Integers: `Int64`
   - Numerics: `float64`
   - Booleans: `boolean`
   - Timestamps: `datetime64`
   - Strings: `string`
3. Adds missing columns as NULL
4. Writes Parquet file with Snappy compression
5. Uploads to MinIO `staging` bucket at `{schema}/{table_name}/data_{timestamp}.parquet`

**Output:** Updated metadata with Parquet paths

**Format:** Apache Parquet with Snappy compression

---

### 6. `create_hive_tables`

**Purpose:** Create or update Hive tables via Trino.

**Logic:**
1. Connects to Trino
2. Maps column types to Hive types:
   - `string` → `VARCHAR`
   - `integer` → `BIGINT`
   - `numeric` → `DOUBLE`
   - `boolean` → `BOOLEAN`
   - `timestamp` → `TIMESTAMP`
   - `date` → `DATE`
3. Executes `CREATE TABLE IF NOT EXISTS` with:
   - Format: `PARQUET`
   - External location: `s3a://staging/{schema}/{table_name}/`
4. Handles special characters in column names with quoting

**Output:** Hive tables accessible via Trino

**SQL Example:**
```sql
CREATE TABLE IF NOT EXISTS default.fao_landings (
  fao_area VARCHAR,
  country VARCHAR,
  landings DOUBLE,
  year BIGINT
)
WITH (
  format = 'PARQUET',
  external_location = 's3a://staging/default/fao_landings/'
)
```

---

### 7. `ingest_metadata_to_datahub`

**Purpose:** Upload dataset metadata to DataHub for discovery and lineage.

**Logic:**
- Prepares DataHub metadata entities
- Includes:
  - Dataset properties (name, description, source file)
  - Schema metadata (columns, types, descriptions)
  - Custom properties (row count, README path)
- Logs metadata for each dataset

**Note:** Current implementation logs metadata. Full DataHub integration requires DataHub Python SDK or REST API with authentication.

---

### 8. `refresh_superset`

**Purpose:** Refresh Superset datasets to reflect new tables.

**Logic:**
- Identifies new datasets
- Triggers Superset dataset sync (requires Superset API)

**Note:** Current implementation logs actions. Full integration requires Superset API authentication.

---

### 9. `move_to_processed`

**Purpose:** Archive successfully processed files to `processed` bucket.

**Logic:**
- Copies files from `raw` to `processed` bucket
- Only moves files that completed Parquet conversion successfully
- Maintains folder structure

**Output:** Archived files in `processed` bucket

---

### 10. `record_audit`

**Purpose:** Record ingestion results in PostgreSQL audit table.

**Logic:**
- Inserts records into `ingestion_audit` table
- Fields:
  - `file_path`: Original S3 object name
  - `file_hash`: MD5 hash of filename
  - `table_name`: Target Hive table
  - `readme_path`: Associated README path
  - `rows_appended`: Number of rows ingested
  - `status`: `success` or `failed`
  - `error_message`: Error details if failed
  - `processed_at`: Timestamp

**Output:** Audit trail in PostgreSQL

---

### 11. `cleanup_temp_files`

**Purpose:** Delete temporary downloaded files.

**Logic:**
- Deletes CSV and README files from temp directory
- Cleans up disk space

---

## Configuration

### Environment Variables

The DAG uses the following environment variables (configured in `docker-compose.yml`):

| Variable | Default | Description |
|----------|---------|-------------|
| `MINIO_ENDPOINT` | `minio:9000` | MinIO server endpoint |
| `MINIO_ACCESS_KEY` | From `.env` | MinIO access key |
| `MINIO_SECRET_KEY` | From `.env` | MinIO secret key |
| `POSTGRES_HOST` | `postgres` | PostgreSQL host |
| `POSTGRES_PORT` | `5432` | PostgreSQL port |
| `POSTGRES_DB` | `datahub` | PostgreSQL database |
| `POSTGRES_USER` | `postgres` | PostgreSQL user |
| `POSTGRES_PASSWORD` | From `.env` | PostgreSQL password |
| `TRINO_HOST` | `trino` | Trino host |
| `TRINO_PORT` | `8080` | Trino port |
| `TRINO_USER` | `admin` | Trino user |

### DAG Parameters

| Parameter | Value | Description |
|-----------|-------|-------------|
| `schedule_interval` | `@hourly` | Run every hour |
| `catchup` | `False` | Don't backfill missed runs |
| `max_active_runs` | `1` | Only one DAG run at a time |
| `retries` | `2` | Retry failed tasks twice |
| `retry_delay` | `5 minutes` | Wait 5 min before retry |

---

## Usage

### Starting the DAG

1. **Build and start Airflow services:**
   ```bash
   docker-compose build airflow-init airflow-scheduler airflow-webserver
   docker-compose up -d airflow-init airflow-scheduler airflow-webserver
   ```

2. **Access Airflow UI:**
   - URL: http://localhost:8081
   - Default credentials: `admin` / `admin` (check `.env` for actual values)

3. **Enable the DAG:**
   - Navigate to DAGs page
   - Find `comprehensive_csv_ingestion`
   - Toggle the switch to "On"

4. **Trigger manually (optional):**
   - Click on the DAG name
   - Click "Trigger DAG" button

### Uploading CSV Files

1. **Upload via MinIO Console:**
   - URL: http://localhost:9001
   - Login: `minioadmin` / `minioadmin`
   - Navigate to `raw` bucket
   - Upload CSV files

2. **Upload with README (recommended):**
   ```
   raw/
   └── my_dataset/
       ├── README.txt        # Schema definition
       └── data.csv          # CSV file
   ```

3. **README Format Example:**
   ```
   README – My Dataset Title
   =========================

   Summary
   -------
   This dataset contains information about...

   Schema
   ------
   - column_name (VARCHAR): Description of column
   - another_column (INTEGER): Another description
   - numeric_column (DOUBLE): Numeric values
   ```

### Monitoring

1. **Airflow UI:**
   - View DAG runs: http://localhost:8081/dags/comprehensive_csv_ingestion
   - Check task logs: Click on task → View Log
   - View XCom data: Click on task → XCom

2. **PostgreSQL Audit:**
   ```bash
   docker exec -it postgres psql -U postgres -d datahub
   ```
   ```sql
   -- View recent ingestions
   SELECT file_path, table_name, rows_appended, status, processed_at
   FROM ingestion_audit
   ORDER BY processed_at DESC
   LIMIT 20;

   -- View statistics
   SELECT
       COUNT(*) as total_files,
       SUM(rows_appended) as total_rows,
       COUNT(DISTINCT table_name) as unique_tables,
       COUNT(CASE WHEN status = 'success' THEN 1 END) as successful,
       COUNT(CASE WHEN status = 'failed' THEN 1 END) as failed
   FROM ingestion_audit;
   ```

3. **Trino Tables:**
   ```bash
   docker exec -it trino trino
   ```
   ```sql
   SHOW TABLES;
   SELECT * FROM default.your_table_name LIMIT 10;
   ```

---

## Troubleshooting

### Issue: DAG Not Appearing

**Solution:**
1. Check Airflow logs:
   ```bash
   docker-compose logs airflow-scheduler
   ```
2. Verify DAG file has no syntax errors:
   ```bash
   docker exec airflow-scheduler python /opt/airflow/dags/comprehensive_csv_ingestion_dag.py
   ```

### Issue: Task Fails with Import Error

**Solution:**
1. Verify ingestion scripts are mounted:
   ```bash
   docker exec airflow-scheduler ls -la /opt/airflow/dags/ingestion_scripts/
   ```
2. Check requirements are installed:
   ```bash
   docker exec airflow-scheduler pip list | grep -E "minio|trino|pandas|chardet"
   ```

### Issue: Cannot Connect to MinIO

**Solution:**
1. Verify MinIO is running:
   ```bash
   docker-compose ps minio
   ```
2. Test MinIO connection:
   ```bash
   docker exec airflow-scheduler python -c "from minio import Minio; client = Minio('minio:9000', access_key='minioadmin', secret_key='minioadmin', secure=False); print(client.bucket_exists('raw'))"
   ```

### Issue: Trino Table Creation Fails

**Solution:**
1. Check Trino is running:
   ```bash
   docker-compose ps trino
   ```
2. Verify Hive catalog:
   ```bash
   docker exec -it trino trino --execute "SHOW CATALOGS;"
   ```
3. Check S3A configuration in `trino/etc/core-site.xml`

### Issue: Files Not Being Detected

**Solution:**
1. Verify files are in `raw` bucket:
   ```bash
   docker exec minio sh -c "ls -la /data/raw/"
   ```
2. Check file extensions are `.csv` (case-sensitive)
3. Review task logs in Airflow UI

---

## Differences from ingestion-service

| Feature | ingestion-service | Airflow DAG |
|---------|------------------|-------------|
| **Scheduling** | Continuous daemon | Hourly schedule |
| **Visibility** | Logs only | Full Airflow UI |
| **Monitoring** | Limited | Task-level metrics |
| **Error Handling** | Basic try-catch | Retry logic, alerting |
| **Parallel Processing** | Sequential | Parallel task execution possible |
| **State Management** | JSON + PostgreSQL | Airflow metadata DB |
| **Debugging** | Logs | Logs + XCom + UI |
| **Extensibility** | Modify Python script | Add tasks to DAG |
| **Resource Usage** | Always running | On-demand |

---

## Advanced Configuration

### Changing Schedule

Edit `schedule_interval` in DAG definition:

```python
dag = DAG(
    'comprehensive_csv_ingestion',
    schedule_interval='@daily',  # Once per day at midnight
    # or
    schedule_interval='*/15 * * * *',  # Every 15 minutes
    ...
)
```

### Adding Email Alerts

Configure email in `airflow.cfg`:

```ini
[email]
email_backend = airflow.utils.email.send_email_smtp

[smtp]
smtp_host = smtp.gmail.com
smtp_starttls = True
smtp_ssl = False
smtp_user = your-email@gmail.com
smtp_password = your-app-password
smtp_port = 587
smtp_mail_from = your-email@gmail.com
```

Update DAG `default_args`:

```python
default_args = {
    'email': ['alerts@surimi-project.eu'],
    'email_on_failure': True,
    'email_on_retry': False,
}
```

### Processing Multiple Files in Parallel

Add dynamic task mapping (Airflow 2.3+):

```python
@task
def process_single_file(file_info):
    # Process one file
    pass

process_tasks = process_single_file.expand(file_info=csv_files)
```

---

## Migration from ingestion-service

### Step 1: Test DAG with Existing Data

1. Upload test CSV to `raw` bucket
2. Trigger DAG manually
3. Verify Parquet creation and Hive table

### Step 2: Run Both in Parallel (Validation)

1. Keep `ingestion-service` running
2. Enable Airflow DAG
3. Compare results in audit table

### Step 3: Decommission ingestion-service

1. Stop the service:
   ```bash
   docker-compose stop ingestion-service
   ```

2. Remove from `docker-compose.yml` (optional):
   ```bash
   # Comment out or remove ingestion-service section
   ```

3. Rebuild:
   ```bash
   docker-compose up -d
   ```

---

## Performance Considerations

- **Batch Size:** DAG processes all files in a single run. For large batches (100+ files), consider splitting into multiple runs.
- **Parallelism:** Current implementation is sequential. Use Airflow task groups or dynamic tasks for parallel processing.
- **Temp Storage:** Ensure Airflow workers have sufficient disk space for temporary CSV downloads.
- **Memory:** Parquet conversion requires loading CSV into memory. Monitor memory usage for large files.

---

## Future Enhancements

1. **Dynamic Task Generation:** Create one task per CSV file for parallel processing
2. **DataHub Integration:** Full metadata ingestion using DataHub Python SDK
3. **Superset Integration:** Automated dataset refresh via Superset API
4. **Data Quality Checks:** Add Great Expectations for validation
5. **Incremental Loads:** Support append vs. replace strategies
6. **Partitioning:** Add partition support for large datasets
7. **Schema Evolution:** Handle schema changes gracefully

---

## Support

For issues or questions:
- Check Airflow logs: `docker-compose logs airflow-scheduler`
- Review task logs in Airflow UI
- Check audit table: `SELECT * FROM ingestion_audit WHERE status = 'failed'`
- Consult `ARCHITECTURE_GUIDE.md` for system architecture

---

**Last Updated:** 2025-12-11
**Version:** 1.0
**Author:** SURIMI Data Team
