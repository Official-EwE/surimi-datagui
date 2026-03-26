# SURIMI Ingestion Pipeline - Reset & Management Scripts

Utility scripts for managing the CSV ingestion pipeline.

## Available Scripts

### 1. `reset_all.sh` - Complete Reset
Resets **everything** in the ingestion pipeline.

**What it deletes:**
- ✅ All audit records (PostgreSQL)
- ✅ All Hive tables (Trino)
- ✅ All files in `staging/` bucket
- ✅ All files in `processed/` bucket
- ⚠️ Does NOT delete files from `raw/` bucket (your source files are safe)

**Usage:**
```bash
cd scripts/airflow
./reset_all.sh
```

**When to use:**
- Starting fresh with the pipeline
- Testing the complete ingestion flow
- Clearing all accumulated data

---

### 2. `reset_table.sh` - Reset Specific Table
Resets data for **one specific table only**.

**What it deletes:**
- ✅ Audit records for the specified table
- ✅ Hive table in Trino
- ✅ Parquet files in `hive/<schema>/<table>/`
- ✅ CSV files in `processed/` matching the table name

**Usage:**
```bash
cd scripts/airflow
./reset_table.sh <table_name>

# Example:
./reset_table.sh test
./reset_table.sh fisheries.catches
```

**When to use:**
- Reprocessing a single dataset
- Fixing issues with one specific table
- Removing a table you no longer need

---

### 3. `reset_audit_only.sh` - Reset Audit Table Only
Clears **only** the audit table, keeping all data intact.

**What it deletes:**
- ✅ All audit records (PostgreSQL)

**What it keeps:**
- ✅ Hive tables (Trino)
- ✅ Files in all MinIO buckets

**Usage:**
```bash
cd scripts/airflow
./reset_audit_only.sh
```

**Effect:**
Files will be **reprocessed** on the next DAG run (since audit history is cleared).

**When to use:**
- Forcing reprocessing without deleting existing tables
- Testing deduplication logic
- After manually fixing data issues

---

### 4. `status.sh` - Pipeline Status Report
Shows comprehensive status of the entire ingestion pipeline.

**What it shows:**
- ✅ Audit table statistics (total files, tables, rows, success/failure counts)
- ✅ Recent ingestions (last 5)
- ✅ Hive tables with row counts
- ✅ MinIO bucket file counts (raw, staging, processed)
- ✅ Airflow DAG status

**Usage:**
```bash
cd scripts/airflow
./status.sh
```

**Example Output:**
```
==========================================
SURIMI INGESTION PIPELINE STATUS
==========================================

1. AUDIT TABLE
----------------------------------------
 total_files | unique_tables | total_rows | successful | failed
-------------+---------------+------------+------------+--------
          12 |             3 |      45678 |         12 |      0

2. RECENT INGESTIONS (Last 5)
----------------------------------------
 table_name | rows_appended |  status  |     processed_at
------------+---------------+----------+---------------------
 test       |          9    | success  | 2025-12-12 15:45:23
 mydataset  |        1234   | success  | 2025-12-12 14:30:15

3. HIVE TABLES
----------------------------------------
Table: test
  Rows: 9
Table: mydataset
  Rows: 1234

4. MINIO BUCKETS
----------------------------------------
Raw bucket:
  CSV files: 0

Staging bucket:
  CSV files: 0
  Parquet files: 3

Processed bucket:
  CSV files: 12
```

**When to use:**
- Checking pipeline health
- Monitoring ingestion progress
- Debugging issues
- Verifying reset operations

---

## Quick Reference

| Task | Script | Caution Level |
|------|--------|---------------|
| Check status | `./status.sh` | ✅ Safe (read-only) |
| Reset audit only | `./reset_audit_only.sh` | ⚠️ Medium (triggers reprocessing) |
| Reset one table | `./reset_table.sh <table>` | ⚠️ Medium (deletes table data) |
| Reset everything | `./reset_all.sh` | 🔴 High (deletes all data) |

---

## Safety Features

All destructive scripts:
- ✅ Ask for confirmation before proceeding
- ✅ Show what will be deleted
- ✅ Provide summary after completion
- ✅ Exit on errors (`set -e`)
- ✅ Keep `raw/` bucket files safe (your source data)

---

## Common Workflows

### Workflow 1: Fresh Start
```bash
# Reset everything
./reset_all.sh

# Check status
./status.sh

# Upload new CSV to raw/ bucket
# Trigger DAG or wait for scheduled run
```

### Workflow 2: Reprocess One Table
```bash
# Reset specific table
./reset_table.sh test

# Re-upload CSV to raw/test/
# Trigger DAG
```

### Workflow 3: Force Reprocessing (Keep Data)
```bash
# Clear audit only
./reset_audit_only.sh

# Files will be reprocessed but tables remain
# Useful for testing deduplication
```

### Workflow 4: Monitor Pipeline
```bash
# Run status check
./status.sh

# Or continuously monitor
watch -n 10 './status.sh'
```

---

## Troubleshooting

### Script Permission Denied
```bash
chmod +x scripts/airflow/*.sh
```

### Docker Container Not Found
Ensure all containers are running:
```bash
docker-compose ps
```

### PostgreSQL Connection Failed
Check if postgres container is healthy:
```bash
docker-compose logs postgres
```

### Trino Connection Failed
Check if trino container is healthy:
```bash
docker-compose logs trino
```

---

## Notes

- Scripts must be run from the project root or the `scripts/airflow/` directory
- All scripts require Docker containers to be running
- `reset_all.sh` takes 10-30 seconds to complete (depending on data volume)
- After reset, next DAG run will create fresh tables and metadata

---

**Last Updated:** 2025-12-12
