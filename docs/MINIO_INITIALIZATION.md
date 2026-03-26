# MinIO Initialization Guide

## Overview

MinIO is automatically bootstrapped on startup by the `minio-init` service in `docker-compose.yml`.
This ensures the `data` bucket exists, folder documentation objects are created, and an optional
read-only user is provisioned.

## What Gets Bootstrapped

- Bucket: `data` (or `MINIO_BUCKET` if overridden)
- Folder docs:
  - `raw/_README_Upload_CSV_Here.txt`
  - `staging/_README_Temporary_Processing_Only.txt`
  - `processed/_README_CSV_Archive.txt`
- Parquet tables are written later under `hive/` during ingestion
- Creates the `minio-processed-readonly` policy for processed-only reads

## How It Works

- Service: `minio-init` (one-shot)
- Script: `minio/minio_bootstrap.sh`
- Trigger: runs after MinIO health check succeeds

## Manual Run (Optional)

If you want to re-run the bootstrap without restarting everything:

```bash
docker compose run --rm minio-init
```

## Verification

```bash
docker exec minio mc ls myminio/
docker exec minio mc ls myminio/data/
docker exec minio mc cat myminio/data/raw/_README_Upload_CSV_Here.txt
```

## Troubleshooting

### Read-only user not created

- Ensure `PROCESSED_PREFIX` is set in `.env` (defaults to `processed/`)
- Re-run: `docker compose run --rm minio-init`

### Bucket missing

- Check `minio-init` logs: `docker compose logs --tail=200 minio-init`
- Re-run: `docker compose run --rm minio-init`

## Related Documentation

- [QUICKSTART.md](../QUICKSTART.md)
- [FOLDER_DOCUMENTATION.md](FOLDER_DOCUMENTATION.md)
