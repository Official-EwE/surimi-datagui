# Hive Schema Naming Convention

## Overview

The DAG automatically determines Hive schema names based on your folder structure, eliminating the need for the generic "default" schema. This provides better organization and more intuitive table namespaces.

---

## How It Works

### Schema Extraction Logic

The system analyzes the folder path within the `raw/` prefix to determine the appropriate schema:

```
raw/{schema}/{dataset}/file.csv  → Schema: {schema}, Table: {dataset}
raw/{dataset}/file.csv           → Schema: {HIVE_DEFAULT_SCHEMA}, Table: {dataset}
raw/file.csv                     → Schema: {HIVE_DEFAULT_SCHEMA}, Table: (from README or auto-detected)
```

---

## Configuration

### Environment Variables

```yaml
HIVE_PREFIX: hive/             # Root folder for all Hive tables (default: 'hive/')
HIVE_DEFAULT_SCHEMA: tables    # Default schema name (from .env; code fallback is 'default')
```

**HIVE_PREFIX**: Root folder in MinIO where all Parquet tables are stored
- All Hive tables stored under: `bucket/{HIVE_PREFIX}{schema}/{table}/`
- Example: `s3://data/hive/fisheries/catches/data.parquet`
- Keeps Parquet files separate from temporary CSV files

**HIVE_DEFAULT_SCHEMA**: Sets the schema name for:
- Single-level folder structures
- Files uploaded directly to `raw/`
- When folder structure doesn't indicate a schema

**Recommended values:**
- `tables` - Generic, works for simple setups
- `surimi` - Project-specific, for SURIMI project
- `data` - Simple and clear
- Your domain name (e.g., `fisheries`, `analytics`, `datasets`)

---

## Examples

### Example 1: SURIMI Project (Recommended)

**Configuration:**
```yaml
environment:
  HIVE_DEFAULT_SCHEMA: surimi
```

**Upload:**
```
raw/eu-catches-2023/data.csv
```

**Result:**
- Schema: `surimi`
- Table: `eu_catches_2023`
- Query: `SELECT * FROM hive.surimi.eu_catches_2023`

---

### Example 2: Multi-Domain Organization (Advanced)

**Upload structure:**
```
raw/fisheries/catches/data.csv
raw/fisheries/landings/data.csv
raw/analytics/daily-metrics/data.csv
raw/analytics/weekly-summary/data.csv
raw/misc-data/data.csv
```

**Configuration:**
```yaml
environment:
  HIVE_DEFAULT_SCHEMA: misc  # For single-level folders
```

**Results:**
| File Path | Schema | Table | Query |
|-----------|--------|-------|-------|
| `raw/fisheries/catches/` | `fisheries` | `catches` | `hive.fisheries.catches` |
| `raw/fisheries/landings/` | `fisheries` | `landings` | `hive.fisheries.landings` |
| `raw/analytics/daily-metrics/` | `analytics` | `daily_metrics` | `hive.analytics.daily_metrics` |
| `raw/analytics/weekly-summary/` | `analytics` | `weekly_summary` | `hive.analytics.weekly_summary` |
| `raw/misc-data/` | `misc` | `misc_data` | `hive.misc.misc_data` |

**Benefits:**
- Logically grouped tables by domain
- Easy to grant permissions per schema
- Clear organization in DataHub and Superset

---

### Example 3: Simple Setup (Single Schema)

**Configuration:**
```yaml
environment:
  HIVE_DEFAULT_SCHEMA: tables
```

**Upload:**
```
raw/dataset1/data.csv
raw/dataset2/data.csv
raw/dataset3/data.csv
```

**Result:**
All tables in `tables` schema:
- `hive.tables.dataset1`
- `hive.tables.dataset2`
- `hive.tables.dataset3`

---

## Migration from "default" Schema

If you have existing tables in the `default` schema, you can:

### Option 1: Keep using "default"
```yaml
HIVE_DEFAULT_SCHEMA: default
```

### Option 2: Migrate to new schema
```sql
-- In Trino CLI
CREATE SCHEMA IF NOT EXISTS hive.surimi;

-- For each table:
CREATE TABLE hive.surimi.eu_catches_2023 AS
SELECT * FROM hive.default.eu_catches_2023;

DROP TABLE hive.default.eu_catches_2023;
```

### Option 3: Fresh start
- Drop old tables
- Re-upload data with new folder structure
- Tables automatically created in correct schema

---

## Best Practices

### 1. **Choose a meaningful default schema**
```yaml
# Good for single-domain projects
HIVE_DEFAULT_SCHEMA: surimi

# Good for multi-domain projects with misc data
HIVE_DEFAULT_SCHEMA: general
```

### 2. **Use two-level folders for multi-domain setups**
```
raw/
├── fisheries/
│   ├── catches/
│   ├── landings/
│   └── quotas/
├── analytics/
│   ├── daily-metrics/
│   └── weekly-summary/
└── reference/
    ├── countries/
    └── species/
```

This creates three schemas: `fisheries`, `analytics`, `reference`

### 3. **Use single-level folders for simple setups**
```
raw/
├── eu-catches/
├── landings/
└── quotas/
```

All tables in one schema (e.g., `surimi`)

### 4. **Avoid special characters in folder names**
- Use lowercase
- Use hyphens or underscores
- Avoid spaces, dots, or special characters

**Good:**
- `raw/fisheries/eu-catches/`
- `raw/analytics/daily_metrics/`

**Bad:**
- `raw/Fisheries & Aquaculture/EU Catches (2023)/`  ❌

---

## DataHub Integration

The schema name is automatically propagated to DataHub:

**Dataset URN format:**
```
urn:li:dataset:(urn:li:dataPlatform:trino,hive.{schema}.{table},PROD)
```

**Examples:**
- `urn:li:dataset:(urn:li:dataPlatform:trino,hive.fisheries.catches,PROD)`
- `urn:li:dataset:(urn:li:dataPlatform:trino,hive.surimi.eu_catches_2023,PROD)`

This enables:
- Schema-level browsing in DataHub
- Better data discovery
- Logical grouping of related datasets

---

## Querying Tables

### Via Trino CLI

```bash
# Connect to Trino
docker exec -it trino trino

# List schemas
SHOW SCHEMAS FROM hive;

# List tables in a schema
SHOW TABLES FROM hive.fisheries;

# Query a table
SELECT * FROM hive.fisheries.catches LIMIT 10;

# Cross-schema joins
SELECT
  c.country,
  c.catch_tonnes,
  m.metric_value
FROM hive.fisheries.catches c
JOIN hive.analytics.daily_metrics m
  ON c.date = m.date;
```

### Via Superset

Navigate to: **Data → Databases → Trino**

SQL Lab query:
```sql
SELECT schema_name, COUNT(*) as table_count
FROM information_schema.tables
WHERE table_schema != 'information_schema'
GROUP BY schema_name
ORDER BY schema_name;
```

---

## Troubleshooting

### Issue: Tables still created in "default" schema

**Cause:** `HIVE_DEFAULT_SCHEMA` not set or old Airflow containers cached environment

**Solution:**
```bash
# Set environment variable
export HIVE_DEFAULT_SCHEMA=surimi

# Restart Airflow
docker-compose restart airflow-scheduler airflow-webserver

# Verify environment variable
docker exec airflow-scheduler env | grep HIVE_DEFAULT_SCHEMA
```

---

### Issue: Schema name is numeric (e.g., "2023")

**Cause:** Folder structure like `raw/2023/eu-catches/`

**Solution:** Rename folders to avoid leading numbers:
```
# Bad
raw/2023/catches/

# Good
raw/catches-2023/
raw/datasets/catches-2023/
```

---

### Issue: Schema name contains hyphens

**Result:** Works fine! Hive converts to valid identifiers automatically.

Example:
- Folder: `raw/eu-data/catches-2023/`
- Schema: `eu-data` (stored as `eu_data` in Hive)
- Table: `catches-2023` (stored as `catches_2023`)

---

## Summary

| Folder Structure | HIVE_DEFAULT_SCHEMA | Resulting Schema | Use Case |
|------------------|---------------------|------------------|----------|
| `raw/dataset/` | `surimi` | `surimi` | Simple single-domain project |
| `raw/domain/dataset/` | `tables` | `domain` | Multi-domain organization |
| `raw/` (direct upload) | `general` | `general` | Ad-hoc data |

**Recommended for SURIMI:**
```yaml
HIVE_DEFAULT_SCHEMA: surimi
```

Upload files to `raw/dataset-name/` and get tables in `hive.surimi.*` schema.
