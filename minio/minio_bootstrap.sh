#!/bin/sh
# Bootstrap MinIO buckets and read-only user/policy.

set -e

MINIO_ENDPOINT="${MINIO_ENDPOINT:-http://minio:9000}"
MINIO_ACCESS_KEY="${MINIO_ROOT_USER:-${MINIO_ACCESS_KEY:-minioadmin}}"
MINIO_SECRET_KEY="${MINIO_ROOT_PASSWORD:-${MINIO_SECRET_KEY:-minioadmin}}"
MINIO_BUCKET="${MINIO_BUCKET:-data}"
PROCESSED_PREFIX="${PROCESSED_PREFIX:-processed/}"
PROCESSED_PREFIX="${PROCESSED_PREFIX%/}"

echo "Bootstrapping MinIO at ${MINIO_ENDPOINT}..."

mc alias set myminio "$MINIO_ENDPOINT" "$MINIO_ACCESS_KEY" "$MINIO_SECRET_KEY"

if mc ls "myminio/${MINIO_BUCKET}" >/dev/null 2>&1; then
  echo "Bucket '${MINIO_BUCKET}' already exists."
else
  echo "Creating bucket '${MINIO_BUCKET}'..."
  mc mb "myminio/${MINIO_BUCKET}"
fi

echo "Creating folder documentation objects..."

mc pipe "myminio/${MINIO_BUCKET}/raw/_README_Upload_CSV_Here.txt" <<'EOF'
# RAW FOLDER - CSV Upload Location

Upload your CSV files here for automatic ingestion.

Structure:
- Single-level: raw/dataset.csv -> Table: dataset (Schema: tables)
- Two-level: raw/fisheries/catches.csv -> Table: catches (Schema: fisheries)

The Airflow DAG scans this folder every hour and automatically:
1. Detects new CSV files
2. Parses README.txt (optional) or auto-detects schema
3. Converts to analytical tables
4. Archives originals to processed/

For schema definitions, add README.txt in the same folder as your CSV.
Last updated: 2025-01-15
EOF

mc pipe "myminio/${MINIO_BUCKET}/staging/_README_Temporary_Processing_Only.txt" <<'EOF'
# STAGING FOLDER - Temporary Processing

System-managed folder for CSV processing. Do not upload files here.

Files are moved here during conversion and removed after processing.
If files remain here for extended periods, check Airflow logs.

Last updated: 2025-01-15
EOF

mc pipe "myminio/${MINIO_BUCKET}/processed/_README_CSV_Archive.txt" <<'EOF'
# PROCESSED FOLDER - CSV Archive

Original CSV files archived after successful ingestion.

Purpose: Audit trail, compliance, debugging, re-ingestion if needed.
Files here are NOT queried directly - use Trino to query downstream tables instead.

Last updated: 2025-01-15
EOF

if ! mc admin policy info myminio minio-processed-readonly >/dev/null 2>&1; then
  cat <<EOF > /tmp/minio-processed-readonly.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Action": ["s3:ListBucket"],
      "Effect": "Allow",
      "Resource": [
        "arn:aws:s3:::${MINIO_BUCKET}"
      ],
      "Condition": {
        "StringLike": {
          "s3:prefix": [
            "${PROCESSED_PREFIX}",
            "${PROCESSED_PREFIX}/*"
          ]
        }
      }
    },
    {
      "Action": ["s3:GetObject"],
      "Effect": "Allow",
      "Resource": [
        "arn:aws:s3:::${MINIO_BUCKET}/${PROCESSED_PREFIX}/*"
      ]
    }
  ]
}
EOF
  mc admin policy create myminio minio-processed-readonly /tmp/minio-processed-readonly.json
  echo "Created 'minio-processed-readonly' policy."
else
  echo "Policy 'minio-processed-readonly' already exists."
fi

echo "MinIO bootstrap complete."
