#!/bin/bash
# Add Trino database connection to Superset using superset CLI

echo "Checking if Trino connection exists..."

TRINO_HOST="${TRINO_HOST:-trino}"
TRINO_PORT="${TRINO_PORT:-8080}"
TRINO_CATALOG="${TRINO_CATALOG:-hive}"
TRINO_SCHEMA="${TRINO_SCHEMA:-default}"
TRINO_USER="${TRINO_USER:-admin}"

TRINO_URI="trino://${TRINO_USER}@${TRINO_HOST}:${TRINO_PORT}/${TRINO_CATALOG}/${TRINO_SCHEMA}"

# Use superset CLI to add/update the database connection
superset set-database-uri \
    --database_name "Trino (Hive Catalog)" \
    --uri "${TRINO_URI}" 2>&1 | grep -v "UserWarning" | grep -v "flask_limiter" | grep -v "No PIL installation"

if [ $? -eq 0 ]; then
    echo "✓ Trino database connection configured successfully"
else
    echo "⚠ Warning: Failed to configure Trino connection"
    exit 1
fi
