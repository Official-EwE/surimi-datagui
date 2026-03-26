# MinIO Folder Documentation

## Overview

Each folder in the MinIO `data` bucket contains a `_README_*.txt` object that describes the folder's purpose, usage, and workflows.

## Purpose

These information files help users understand:
- What each folder is for
- How the ingestion pipeline uses the folder
- What actions users should or shouldn't take
- How to troubleshoot issues

## File Naming Convention

**File Names:**
- `raw/_README_Upload_CSV_Here.txt`
- `staging/_README_Temporary_Processing_Only.txt`
- `processed/_README_CSV_Archive.txt`

This naming convention was specifically chosen to:
- ✅ **NOT** interfere with the Airflow ingestion pipeline
- ✅ Be easily identifiable and distinguishable from data files
- ✅ Not be confused with README.txt (which is used for CSV schema definitions)

## Pipeline Compatibility

The Airflow ingestion DAG (comprehensive_csv_ingestion_dag.py:113) only picks up files matching:
- `readme.txt`
- `readme.md`
- `manifest.txt`

**Test Results:**
```
IGNORED: data/raw/_README_Upload_CSV_Here.txt  ✓ Safe
PICKED UP: data/raw/README.txt             ✓ Expected
PICKED UP: data/raw/readme.md              ✓ Expected
PICKED UP: data/raw/manifest.txt           ✓ Expected
IGNORED: data/raw/fisheries/_README_Upload_CSV_Here.txt ✓ Safe
```

## Folder Documentation Files

### 1. `data/raw/_README_Upload_CSV_Here.txt`

**Purpose:** CSV Upload Location

**Key Information:**
- How to upload CSV files (single-level vs two-level folder structure)
- Automatic processing workflow (DAG scans every hour)
- Optional README.txt format for schema definitions
- Supported formats and multilingual capabilities
- Important usage notes

**Audience:** Data engineers, analysts uploading data

---

### 2. `data/staging/_README_Temporary_Processing_Only.txt`

**Purpose:** Temporary CSV Processing

**Key Information:**
- System-managed folder (do not upload here)
- Processing flow (validation, conversion, cleanup)
- Temporary storage duration
- Monitoring instructions for stuck files
- Warning against manual intervention

**Audience:** Data engineers troubleshooting pipeline issues

---

### 3. `data/processed/_README_CSV_Archive.txt`

**Purpose:** CSV Archive

**Key Information:**
- Original CSV files archived after ingestion
- Purpose: Audit trail, compliance, debugging
- Archive structure and file naming conventions
- Retention policy guidance
- How to recover/re-ingest archived data
- Audit trail via PostgreSQL ingestion_audit table

**Audience:** Data engineers, compliance officers

## Automatic Creation

These files are automatically created by the MinIO bootstrap service:

```bash
docker compose run --rm minio-init
```

The bootstrap:
1. Creates the MinIO bucket (`data`)
2. Creates folder documentation objects (`raw/`, `staging/`, `processed/`)
3. Re-runs safely if the bucket already exists

## Manual Updates

To update the folder documentation:

1. Edit the script: `minio/minio_bootstrap.sh`
2. Or manually edit via MinIO container:
   ```bash
   docker exec minio mc cat myminio/data/raw/_README_Upload_CSV_Here.txt
   ```
3. Or via MinIO Console (http://localhost:9001)
   - Navigate to bucket > folder
   - Download the `_README_*.txt` file
   - Edit locally
   - Re-upload

## File Format

All `_README_*.txt` files use Markdown format for:
- Easy readability in text editors
- Formatted display in modern code editors
- Potential future rendering in web UIs

## Content Guidelines

Each `_README_*.txt` file should include:

1. **Header**
   - Folder name
   - One-line purpose statement

2. **Main Sections**
   - Purpose/Overview
   - Usage instructions
   - Workflow description
   - Important warnings

3. **Footer**
   - Last updated date
   - Version information (if applicable)

## Maintenance

### When to Update

Update `_README_*.txt` files when:
- Pipeline behavior changes (e.g., scan interval changes)
- New features are added (e.g., new ingestion modes)
- Folder purposes change
- Troubleshooting steps are updated
- Contact information changes

### Version History

Track changes in git:
```bash
git log --follow -- minio/minio_bootstrap.sh
```

### Consistency

Ensure all `_README_*.txt` files:
- Use consistent formatting (headers, sections)
- Have the same "Last updated" date when updated together
- Reference current URLs and endpoints
- Match actual system behavior

## Viewing Documentation

Users can view the folder documentation:

1. **Via MinIO Console:**
   - Open http://localhost:9001
   - Navigate to bucket: `data`
   - Navigate to folder: `raw/`, `staging/`, or `processed/`
   - Click on the `_README_*.txt` file to view

2. **Via Docker exec:**
   ```bash
   docker exec minio mc cat myminio/data/raw/_README_Upload_CSV_Here.txt
   docker exec minio mc cat myminio/data/staging/_README_Temporary_Processing_Only.txt
   docker exec minio mc cat myminio/data/processed/_README_CSV_Archive.txt
   ```

3. **Via MinIO client (mc):**
   ```bash
   docker exec minio mc cat myminio/data/raw/_README_Upload_CSV_Here.txt
   ```

## Future Enhancements

Potential improvements:

1. **Web UI Integration**
   - Display `_README_*.txt` content in Superset or custom dashboard
   - Render Markdown for better formatting

2. **Automated Validation**
   - Check that `_README_*.txt` exists in all required folders
   - Verify content is up-to-date (compare with script template)

3. **Multi-language Support**
   - Create `_README_.en.txt`, `_README_.de.txt`, etc.
   - Support SURIMI project's multilingual requirements

4. **Interactive Help**
   - Link to full documentation (QUICKSTART.md, OPERATIONS.md)
   - Include QR codes for mobile access

## Related Documentation

- [MINIO_INITIALIZATION.md](MINIO_INITIALIZATION.md) - MinIO setup and troubleshooting
- [QUICKSTART.md](../QUICKSTART.md) - Step-by-step setup guide
- [OPERATIONS.md](OPERATIONS.md) - Day-to-day operations
- [CLAUDE.md](../CLAUDE.md) - Development guide with MinIO commands

## Summary

- `_README_*.txt` files provide in-context documentation for each MinIO folder
- Files are safe and do not interfere with the ingestion pipeline
- Automatically created by `minio/minio_bootstrap.sh` via `minio-init`
- Can be viewed via MinIO Console, CLI, or Docker exec
- Should be kept up-to-date with system changes
