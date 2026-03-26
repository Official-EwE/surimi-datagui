# Table Naming Guide

## Overview

The SURIMI DataLab ingestion service automatically generates table names from your CSV file paths. This guide explains how table names are generated and how to control them.

## Table Naming Rules

### 1. Automatic Naming from Folder Structure

The system uses the folder path after `input/` to generate table names:

**Example:**
```
Path: input/1_Fisheries/1.1_FAO_LANDINGS_FAO_37/Mediterranean and Black Sea.csv
→ Table: fisheries_fao_landings_fao_37
```

**Transformations Applied:**
1. Extract path after `input/`: `1_Fisheries/1.1_FAO_LANDINGS_FAO_37`
2. Remove leading numbers: `Fisheries/FAO_LANDINGS_FAO_37`
3. Replace `/`, spaces, `.`, `-` with `_`: `Fisheries_FAO_LANDINGS_FAO_37`
4. Convert to lowercase: `fisheries_fao_landings_fao_37`
5. Truncate to 100 characters max

### 2. Naming from README Files

If a `README.txt` file exists in the same folder as the CSV file, the table name can be specified:

```
Title: Mediterranean Landings Data
Table: mediterranean_landings

Schema:
- column1 (TYPE): Description
```

The `Table:` directive in the README takes precedence over auto-detection.

### 3. Fallback Naming

If neither folder-based nor README-based naming works, the CSV filename is used:

```
Path: some_folder/My Data File.csv
→ Table: my_data_file
```

## Examples

### Good Folder Structure (Produces Clean Table Names)

```
input/
├── fisheries/
│   ├── fao_landings/
│   │   └── mediterranean.csv          → fisheries_fao_landings
│   └── ices_landings/
│       └── atlantic_northeast.csv     → fisheries_ices_landings
└── abundance/
    └── medits_cpue/
        └── all_species.csv            → abundance_medits_cpue
```

### Poor Folder Structure (Produces Long/Cryptic Names)

```
input/
├── 1_Data/
│   └── 1.1_Data_Type_A/
│       └── data.csv                   → data_type_a
└── tmp_folder_abc123/
    └── file.csv                       → file
```

## Best Practices

### 1. Use Descriptive Folder Names
- ✅ `fisheries/fao_area_37/`
- ❌ `data/folder1/temp/`

### 2. Avoid Leading Numbers
- ✅ `fisheries_eu_dcf/`
- ⚠️ `1_fisheries_eu_dcf/` (numbers will be removed → `fisheries_eu_dcf`)

### 3. Use Underscores in Folder Names
- ✅ `stock_assessment/ices_data/`
- ⚠️ `stock-assessment/ices.data/` (converted to underscores)

### 4. Keep Paths Reasonably Short
- ✅ `fisheries/landings/`
- ⚠️ `very_long_folder_name/another_very_long_folder/yet_another_folder/` (truncated at 100 chars)

### 5. Use README Files for Custom Names
Create a `README.txt` in the folder:
```
Title: Mediterranean Fish Landings
Table: med_fish_landings

Schema:
- year (INTEGER): Year of landing
- species (VARCHAR): Species name
- tonnage (NUMERIC): Total tonnage
```

## Checking Table Names

### Preview Before Ingestion
```bash
./preview_table_names.sh
```

### Check Existing Tables in Trino
```bash
docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"
```

### Query Ingestion Audit Log
```bash
docker exec postgres psql -U postgres -d datahub -c \
  "SELECT DISTINCT table_name, COUNT(*) as files
   FROM ingestion_audit
   GROUP BY table_name
   ORDER BY table_name;"
```

## Resetting and Starting Fresh

If you want to reorganize your data and regenerate table names:

```bash
# Preview what table names will be generated
./preview_table_names.sh

# If satisfied, reset everything and re-ingest
./reset_all.sh
```

⚠️ **Warning:** `reset_all.sh` deletes ALL data including Trino tables, MinIO data, and tracking state!

## Advanced: Schema Namespaces

For very large datasets, you can organize tables into schemas (namespaces):

**Folder Structure:**
```
input/
├── fisheries/
│   ├── landings/
│   │   └── data.csv          → Schema: fisheries, Table: landings
│   └── effort/
│       └── data.csv          → Schema: fisheries, Table: effort
└── abundance/
    └── cpue/
        └── data.csv          → Schema: abundance, Table: cpue
```

The first folder level after `input/` becomes the schema name if configured.

## Troubleshooting

### Problem: Table names are too long
**Solution:** Shorten folder names in the path. The system truncates at 100 characters.

### Problem: Table names contain "tmp_minio_csv_"
**Cause:** This happens when MinIO downloads files to temp directories.
**Solution:** Upload files directly to well-structured folders under `input/`.

### Problem: Multiple files create the same table name
**Cause:** Files in the same folder generate the same table name.
**Solution:**
- Use different folder names for each dataset
- Or use README files to specify unique table names
- Or use the filename (only if files are in the root)

### Problem: Special characters in table names
**Cause:** Folder names contain special characters.
**Solution:** The system automatically converts special characters to underscores. Use simple alphanumeric names with underscores.

## Summary

**Recommended Workflow:**
1. Organize CSV files in clearly named folders under `input/`
2. Use descriptive folder names without leading numbers
3. Run `./preview_table_names.sh` to check generated names
4. Optionally create README files for custom table names
5. Upload to MinIO `raw` bucket
6. Monitor ingestion: `docker-compose logs -f ingestion-service`
7. Query tables in Trino
