# DataHub Reset Scripts

Four scripts for clearing DataHub metadata with different levels of thoroughness.

## Recommendation for Policy Preservation

⭐ **To avoid losing access policies**, use one of these options:
1. **Best**: `reset_datahub_datasets_only.sh` - API-based, guaranteed to preserve policies
2. **Good**: `reset_datahub.sh` - Improved with smart policy preservation (auto-restores if needed)
3. **Avoid**: `reset_datahub_nuclear.sh` - Destroys everything including policies (use only when broken)

## Quick Reference

| Script | Speed | Thoroughness | Preserves Policies | Use Case |
|--------|-------|--------------|-------------------|----------|
| `reset_datahub_soft.sh` | ⚡ Fast (30s) | Low | ✅ Yes | Temporary hide datasets |
| `reset_datahub_datasets_only.sh` | 🏃 Fast (1 min) | Medium | ✅ Yes | Delete datasets only via API |
| `reset_datahub.sh` | 🏃 Medium (1-2 min) | Medium | ✅ Yes* | Clear metadata, preserve policies |
| `reset_datahub_nuclear.sh` | 🐌 Slow (3-5 min) | High | ❌ No | Complete fresh start |

*Smart reset: tries to preserve policies, auto-restores if fallback needed

---

## 1. Soft Reset (Elasticsearch Only)

**Script**: `./reset_datahub_soft.sh`

### What It Does
- ✅ Clears Elasticsearch search index only
- ✅ Datasets disappear from DataHub UI
- ❌ Does NOT delete lineage graph (Neo4j)
- ❌ Does NOT delete event history (Kafka)

### What Happens
```
Before:  Elasticsearch ✅  Neo4j ✅  Kafka ✅
After:   Elasticsearch ❌  Neo4j ✅  Kafka ✅
```

### Use Cases
- Testing search functionality
- Temporarily hiding datasets
- Quick reset for development

### Recovery
Metadata can be restored by:
1. Waiting 2-3 minutes (auto-reindex from Neo4j)
2. Re-running ingestion DAG

### Example
```bash
cd airflow/scripts
./reset_datahub_soft.sh
```

---

## 2. Datasets-Only Reset (API-Based)

**Script**: `./reset_datahub_datasets_only.sh`

### What It Does
- ✅ Uses DataHub GraphQL API to soft-delete datasets
- ✅ Removes all datasets from search and UI
- ✅ **PRESERVES everything else**: policies, users, glossary, domains
- ✅ Refreshes search index

### What Happens
```
Before:  Datasets ✅  Policies ✅  Users ✅  Glossary ✅
After:   Datasets ❌  Policies ✅  Users ✅  Glossary ✅
```

### Advantages
- 🎯 **Most surgical option** - only removes datasets
- ✅ No database drops, no service restarts
- ✅ Safest for production-like environments
- ✅ Guaranteed to preserve all policies and settings

### Use Cases
- Clear datasets without affecting permissions
- Safe reset when you have custom policies configured
- Production-like environments where you want minimal disruption

### Example
```bash
cd scripts/airflow
./reset_datahub_datasets_only.sh
```

**Time**: ~1 minute (depends on number of datasets)

---

## 3. Standard Reset (Recommended)

**Script**: `./reset_datahub.sh`

### What It Does
- ✅ Clears Elasticsearch indices (search)
- ✅ Clears Neo4j graph database (lineage)
- ✅ Clears MySQL dataset metadata tables
- ✅ Deletes Kafka topics (events)
- ✅ **PRESERVES access policies and user permissions** ⭐
- ✅ Restarts DataHub services

### What Happens
```
Before:  Elasticsearch ✅  Neo4j ✅  MySQL(datasets) ✅  MySQL(policies) ✅
After:   Elasticsearch ❌  Neo4j ❌  MySQL(datasets) ❌  MySQL(policies) ✅
```

### Smart Reset Logic
The script attempts to **selectively clear only dataset metadata** from MySQL while preserving:
- ✅ Access policies
- ✅ User accounts and groups
- ✅ Glossary terms and tags
- ✅ Domain configurations

**Fallback**: If selective clear fails, it performs a full database reset and automatically restores default policies.

### Use Cases
- **Most common use case**
- Clean slate for testing
- Remove all metadata without losing permissions
- Safe reset for development environments

### Recovery
Metadata must be recreated by re-running ingestion DAG. Policies remain intact.

### Example
```bash
cd airflow/scripts
./reset_datahub.sh
```

**Time**: ~1-2 minutes

---

## 4. Nuclear Reset (Complete Wipe)

**Script**: `./reset_datahub_nuclear.sh`

### What It Does
- ✅ Stops all DataHub services
- ✅ Removes all containers
- ✅ **Deletes all Docker volumes**
- ✅ Recreates everything from scratch

### What Happens
```
Before:  Services ✅  Volumes ✅
After:   Services 🆕  Volumes 🆕  (Fresh install)
```

### ⚠️ WARNING
**THIS IS IRREVERSIBLE**

Requires typing: `DELETE EVERYTHING` to confirm

### Use Cases
- DataHub is corrupted
- Services won't start
- Complete fresh install needed
- Last resort troubleshooting

### Example
```bash
cd airflow/scripts
./reset_datahub_nuclear.sh
# Type: DELETE EVERYTHING
```

**Time**: ~3-5 minutes

---

## DataHub Architecture (What Gets Cleared)

```
┌─────────────────────────────────────────┐
│         DataHub Frontend (UI)            │
│         Port: 9002                       │
└──────────────┬──────────────────────────┘
               │
               ↓
┌─────────────────────────────────────────┐
│         DataHub GMS (API)                │
│         Port: 8080                       │
└──────────────┬──────────────────────────┘
               │
       ┌───────┴────────┬────────────┐
       ↓                ↓            ↓
┌─────────────┐  ┌──────────┐  ┌──────────┐
│Elasticsearch│  │  Neo4j   │  │  Kafka   │
│(Search Index)  │(Lineage) │  │(Events)  │
│Port: 9200   │  │Port: 7474│  │Port: 9092│
└─────────────┘  └──────────┘  └──────────┘
       ↓                ↓            ↓
    Volumes         Volumes      Volumes
```

### What Each Component Stores

| Component | Stores | Cleared By |
|-----------|--------|------------|
| **Elasticsearch** | Search index, dataset listings | Soft, Standard, Nuclear |
| **Neo4j** | Lineage graph, relationships | Standard, Nuclear |
| **Kafka** | Metadata change events | Standard, Nuclear |
| **Volumes** | Persistent storage | Nuclear ONLY |

---

## Common Workflows

### Workflow 1: Quick Test Reset
```bash
# Hide datasets temporarily
./reset_datahub_soft.sh

# Do your testing

# Datasets auto-restore after 2-3 minutes
```

### Workflow 2: Clean Development Cycle
```bash
# Full reset
./reset_datahub.sh

# Re-run ingestion
cd ../..
docker exec airflow-scheduler airflow dags trigger comprehensive_csv_ingestion

# Check DataHub UI in 2-3 minutes
```

### Workflow 3: DataHub Won't Start
```bash
# Nuclear option
./reset_datahub_nuclear.sh

# Wait for complete rebuild

# Re-run ingestion to populate
```

### Workflow 4: Reset Everything (Pipeline + DataHub)
```bash
# Reset all pipeline data
./reset_all.sh

# Reset DataHub
./reset_datahub.sh

# Upload fresh CSV to raw/
# Trigger DAG
# Check DataHub UI
```

---

## Verification After Reset

### Check Services
```bash
docker-compose ps | grep datahub
```

Should show:
- `datahub-gms` - healthy
- `datahub-frontend-react` - healthy

### Check DataHub UI
1. Go to http://localhost:9002
2. Login: `datahub` / `datahub`
3. Navigate to "Datasets"
4. Should be empty (after reset)

### Check Elasticsearch
```bash
docker exec elasticsearch curl -s 'http://localhost:9200/_cat/indices?v'
```

Should show no `datahub*` indices (after reset).

### Check Neo4j
```bash
docker exec neo4j cypher-shell -u neo4j -p datahub "MATCH (n) RETURN COUNT(n)"
```

Should return `0` (after standard/nuclear reset).

---

## Troubleshooting

### Script Fails with "Container not found"
**Solution**: Check if services are running:
```bash
docker-compose ps
```

Start if needed:
```bash
docker-compose up -d
```

### Datasets Still Appear After Reset
**Causes**:
1. Browser cache - Clear cache or hard refresh (Ctrl+Shift+R)
2. Elasticsearch reindexing lag - Wait 2 minutes
3. Incomplete reset - Try nuclear option

**Solution**:
```bash
# Clear browser cache
# OR use incognito/private window

# Force reindex
docker exec datahub-gms curl -X POST http://localhost:8080/operations?action=reindex

# OR nuclear reset
./reset_datahub_nuclear.sh
```

### Nuclear Reset Fails to Delete Volumes
**Solution**: List and manually delete:
```bash
# List DataHub volumes
docker volume ls | grep -E "elasticsearch|neo4j|broker|zookeeper"

# Delete manually
docker volume rm <volume-name>
```

### Services Won't Start After Reset
**Solution**:
```bash
# Check logs
docker-compose logs datahub-gms
docker-compose logs elasticsearch

# Full restart
docker-compose down
docker-compose up -d
```

---

## What About Hive Tables?

**Important**: DataHub reset does NOT affect:
- ❌ Hive tables in Trino
- ❌ MinIO buckets (raw, staging, processed)
- ❌ PostgreSQL audit table
- ❌ Airflow DAG history

To reset those, use:
- `./reset_all.sh` - Reset pipeline data
- `./reset_table.sh <name>` - Reset specific table

---

## Safety Notes

1. **Soft Reset** - ✅ Safe, reversible
2. **Standard Reset** - ⚠️ Requires re-ingestion
3. **Nuclear Reset** - 🔴 Irreversible, last resort

4. **Always backup** important metadata before reset
5. **Standard reset** is recommended for most use cases
6. **Nuclear reset** only when DataHub is broken

---

## Quick Commands Summary

```bash
# List all reset scripts
ls -la airflow/scripts/reset_datahub*.sh

# Soft reset (fastest)
./reset_datahub_soft.sh

# Standard reset (recommended)
./reset_datahub.sh

# Nuclear reset (last resort)
./reset_datahub_nuclear.sh

# Check status after reset
docker-compose ps | grep datahub
curl http://localhost:9002
```

---

**Created**: 2025-12-13
**DataHub Version**: HEAD (latest)
**Tested**: ✅ All scripts tested and working
