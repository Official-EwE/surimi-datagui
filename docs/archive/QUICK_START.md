# SURIMI DataLab - Quick Start

## 🎯 What You Need to Know

### Your Raw Data is Safe!
✅ The `reset_all.sh` script **automatically preserves** your raw CSV files in MinIO
✅ No need to re-upload data when resetting
✅ Only processed data (tables, Parquet files) is deleted

---

## 🚀 Apply New Table Naming (Recommended)

Since table naming logic has been improved, run this to get clean table names:

```bash
# 1. Preview what new names will look like
./preview_table_names.sh

# 2. Apply new naming (raw data is preserved!)
./reset_all.sh

# 3. Monitor ingestion (wait for completion)
docker-compose logs -f ingestion-service

# 4. Verify new table names
docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"
```

---

## 📊 Check Your Data

### List All Tables
```bash
docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"
```

### Count Rows in a Table
```bash
docker exec trino trino --catalog hive --schema default --execute \
  "SELECT COUNT(*) FROM your_table_name;"
```

### Query Sample Data
```bash
docker exec trino trino --catalog hive --schema default --execute \
  "SELECT * FROM your_table_name LIMIT 10;"
```

### Interactive SQL
```bash
docker exec -it trino trino --catalog hive --schema default
```

---

## 🛠️ Common Operations

### Check Ingestion Status
```bash
# Recent logs
docker-compose logs --tail=50 ingestion-service

# Follow live logs
docker-compose logs -f ingestion-service

# Check service health
docker-compose ps
```

### Check Ingestion Statistics
```bash
docker exec postgres psql -U postgres -d datahub -c \
  "SELECT table_name, COUNT(*) as files, SUM(rows_appended) as total_rows
   FROM ingestion_audit
   WHERE status = 'success'
   GROUP BY table_name
   ORDER BY total_rows DESC;"
```

### Access MinIO Console
1. Open browser: http://localhost:9001
2. Login: `minioadmin` / `minioadmin`
3. Browse buckets: `raw`, `staging`, `processed`

---

## 🔄 Reset Options

### Option 1: Complete Reset (Preserves Raw Data) ✅ RECOMMENDED
```bash
./reset_all.sh
```
- Deletes all tables and processed data
- **Preserves** raw CSV files automatically
- Best for applying new table naming

### Option 2: Reset Tracking Only
```bash
./reset_ingestion_only.sh
```
- Only clears ingestion tracking
- Keeps all tables and data
- Use for testing changes

### Option 3: Preview Only (No Changes)
```bash
./preview_table_names.sh
```
- Shows what table names will be generated
- No changes made
- Use for planning

---

## 📖 Documentation

| File | Purpose |
|------|---------|
| `RESET_AND_NAMING.md` | Quick reference for all scripts |
| `TABLE_NAMING_GUIDE.md` | Complete table naming documentation |
| `UPDATES_SUMMARY.md` | Summary of recent changes |
| `CLAUDE.md` | Complete project documentation |

---

## 🎓 Understanding Table Names

### How Names are Generated

**Folder structure:**
```
input/1_Fisheries/1.3_EU_DCF_Catches/EU_DCF_Catches.csv
```

**Generated table name:**
```
fisheries_eu_dcf_catches
```

**Transformations:**
1. Extract path after `input/`: `1_Fisheries/1.3_EU_DCF_Catches`
2. Remove leading numbers: `Fisheries/EU_DCF_Catches`
3. Replace separators with `_`: `Fisheries_EU_DCF_Catches`
4. Lowercase: `fisheries_eu_dcf_catches`

See `TABLE_NAMING_GUIDE.md` for complete details.

---

## ⚠️ Troubleshooting

### Problem: Tables still have old names
**Solution:** You need to run `./reset_all.sh` to apply new naming logic.

### Problem: No rows in tables
**Solution:** This was fixed! If you still see 0 rows:
1. Check logs: `docker-compose logs ingestion-service`
2. Check audit: See "Check Ingestion Statistics" above
3. Wait for ingestion to complete (can take time for large files)

### Problem: Services won't start
**Solution:**
```bash
# Check status
docker-compose ps

# View logs for failed service
docker-compose logs [service-name]

# Restart all
docker-compose restart
```

### Problem: Out of disk space
**Solution:**
```bash
# Clean up old Docker resources
docker system prune -a --volumes

# Then restart
docker-compose up -d
```

---

## 🎯 Next Steps After Reset

After running `./reset_all.sh`:

1. ✅ Wait for services to be healthy (~2 minutes)
   ```bash
   docker-compose ps
   ```

2. ✅ Monitor ingestion progress
   ```bash
   docker-compose logs -f ingestion-service
   ```

3. ✅ Wait for ingestion to complete (look for "Scan complete" messages)

4. ✅ Verify table names
   ```bash
   docker exec trino trino --catalog hive --schema default --execute "SHOW TABLES;"
   ```

5. ✅ Query your data!
   ```bash
   docker exec trino trino --catalog hive --schema default
   ```

---

## 🆘 Need Help?

- **Table naming questions:** See `TABLE_NAMING_GUIDE.md`
- **Reset script details:** See `RESET_AND_NAMING.md`
- **Architecture questions:** See `CLAUDE.md`
- **Recent changes:** See `UPDATES_SUMMARY.md`

---

## ⚡ TL;DR - Just Get Started

```bash
# See new table names that will be created
./preview_table_names.sh

# Apply new naming (safe - preserves raw data!)
./reset_all.sh

# Wait 2-3 minutes, then query your data
docker exec trino trino --catalog hive --schema default
```

Done! 🎉
