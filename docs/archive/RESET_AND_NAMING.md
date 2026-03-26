# Reset Scripts and Table Naming - Quick Reference

## Available Scripts

### 1. `reset_all.sh` - Complete System Reset
**⚠️ SEMI-DESTRUCTIVE - Preserves raw data!**

**What it deletes:**
- All Trino tables and metadata
- PostgreSQL databases (audit logs, tracking)
- Hive metastore
- Processed Parquet files in MinIO staging bucket
- All Docker volumes

**✅ What it preserves:**
- **Raw CSV files in MinIO `/raw/` bucket** (automatically backed up and restored)

**When to use:**
- Applying new table naming logic
- Starting fresh with existing raw data
- Major reorganization without re-uploading files

**Usage:**
```bash
./reset_all.sh
```

### 2. `reset_ingestion_only.sh` - Reset Tracking Only
**✅ SAFE - Keeps all data!**

Clears ingestion tracking so files are re-processed:
- Clears file tracking cache
- Clears ingestion audit log
- **Keeps** all existing tables and data
- **Keeps** all MinIO files

**When to use:**
- Updated table naming logic (like we just did)
- Want to re-process files with different settings
- Testing ingestion changes without losing data

**Usage:**
```bash
./reset_ingestion_only.sh
```

**Note:** This will create duplicate data if tables already exist! See "Recommended Workflow" below.

### 3. `preview_table_names.sh` - Preview Table Names
**✅ READ-ONLY - No changes made**

Shows what table names will be generated from your CSV files.

**Usage:**
```bash
./preview_table_names.sh
```

## Recommended Workflows

### Workflow A: Complete Fresh Start (Clean Slate)

Use this when you want to start completely fresh:

```bash
# 1. Preview table names
./preview_table_names.sh

# 2. If satisfied, do complete reset
./reset_all.sh

# 3. Wait for services to start (1-2 minutes)
docker-compose ps

# 4. Monitor ingestion
docker-compose logs -f ingestion-service
```

### Workflow B: Update Table Names Without Losing Data

Use this when you've improved naming logic but want to keep existing data:

```bash
# 1. Preview new table names
./preview_table_names.sh

# 2. Drop old tables manually in Trino (only the ones you want to recreate)
docker exec trino trino --catalog hive --schema default

# In Trino shell:
# DROP TABLE tmp_minio_csv_abc123;
# DROP TABLE tmp_minio_csv_xyz789;
# exit;

# 3. Delete corresponding Parquet files from MinIO staging bucket
docker exec minio mc rm --recursive local/staging/default/tmp_minio_csv_abc123/
docker exec minio mc rm --recursive local/staging/default/tmp_minio_csv_xyz789/

# 4. Reset ingestion tracking
./reset_ingestion_only.sh

# 5. Monitor re-ingestion
docker-compose logs -f ingestion-service
```

### Workflow C: Test New Naming Logic (Recommended for Your Case)

Since you just updated the naming logic, here's what I recommend:

```bash
# 1. Rebuild ingestion service with new naming logic
docker-compose build ingestion-service

# 2. Preview what new names will look like
./preview_table_names.sh

# 3. Complete reset to apply new naming
./reset_all.sh

# 4. Monitor ingestion with new table names
docker-compose logs -f ingestion-service

# 5. Verify new table names in Trino
docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"
```

## Table Naming Improvements

The following improvements were made to table naming:

### Before (Old Logic)
```
input/1_Fisheries/1.1_FAO_LANDINGS_FAO_37/Mediterranean.csv
→ tmp_minio_csv_abc123xyz  ❌ Cryptic!
```

### After (New Logic)
```
input/1_Fisheries/1.1_FAO_LANDINGS_FAO_37/Mediterranean.csv
→ fisheries_fao_landings_fao_37  ✅ Clean and descriptive!
```

### What Changed

1. **Path-based naming**: Uses folder structure after `input/`
2. **Number removal**: Removes leading numbers like `1_`, `1.1_`
3. **Clean separators**: Converts `/`, `.`, `-`, spaces to `_`
4. **No temp prefixes**: Removes `tmp_minio_csv_` patterns
5. **Lowercase**: Consistent lowercase naming
6. **Truncation**: Limits to 100 characters

See `TABLE_NAMING_GUIDE.md` for complete details.

## Quick Reference Commands

### Check Current Tables
```bash
# List all tables
docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"

# Count rows in a table
docker exec trino trino --catalog hive --schema default --execute \
  "SELECT COUNT(*) FROM your_table_name;"

# Show table structure
docker exec trino trino --catalog hive --schema default --execute \
  "DESCRIBE your_table_name;"
```

### Check Ingestion Status
```bash
# View recent logs
docker-compose logs --tail=100 ingestion-service

# Check ingestion statistics
docker exec postgres psql -U postgres -d datahub -c \
  "SELECT table_name, COUNT(*) as files, SUM(rows_appended) as total_rows
   FROM ingestion_audit
   WHERE status = 'success'
   GROUP BY table_name
   ORDER BY total_rows DESC;"
```

### Check MinIO Files
```bash
# List CSV files in raw bucket
docker exec minio mc ls --recursive local/raw/

# List Parquet files in staging bucket
docker exec minio mc ls --recursive local/staging/default/
```

## Troubleshooting

### Problem: Old table names still exist after reset
**Solution:** You used `reset_ingestion_only.sh` which doesn't delete tables. Use `reset_all.sh` instead.

### Problem: Duplicate data after re-ingestion
**Cause:** Used `reset_ingestion_only.sh` without dropping tables first.
**Solution:** Either use `reset_all.sh` or manually drop tables before re-ingesting.

### Problem: New table names don't look right
**Solution:** Check the preview first:
```bash
./preview_table_names.sh
```

If needed, reorganize folder structure in MinIO and run again.

### Problem: Services fail to start after reset
**Solution:**
```bash
# Check service status
docker-compose ps

# View logs for failed service
docker-compose logs [service-name]

# Try restarting
docker-compose restart [service-name]
```

## Summary

**For your current situation (refining table names):**

1. ✅ Table naming logic has been improved (already done)
2. Run: `./preview_table_names.sh` to see new names
3. Run: `./reset_all.sh` to apply new naming (deletes old data)
4. Monitor ingestion and verify new table names

**Key files:**
- `reset_all.sh` - Nuclear option (deletes everything)
- `reset_ingestion_only.sh` - Soft reset (keeps data)
- `preview_table_names.sh` - Preview names (read-only)
- `TABLE_NAMING_GUIDE.md` - Detailed naming documentation
