#!/bin/bash
set -e

echo "=========================================="
echo "Starting Superset initialization..."
echo "=========================================="
echo

# Create admin user (skip if already exists)
echo "Step 1/5: Creating admin user..."
superset fab create-admin \
    --username admin \
    --firstname Admin \
    --lastname User \
    --email admin@superset.local \
    --password admin 2>/dev/null || echo "  ℹ Admin user already exists"
echo "  ✓ Admin user ready"
echo

# Initialize the database
echo "Step 2/5: Upgrading database schema..."
superset db upgrade
echo "  ✓ Database schema upgraded"
echo

# Initialize Superset
echo "Step 3/5: Initializing Superset..."
superset init
echo "  ✓ Superset initialized"
echo

# Add Trino database connection
echo "Step 4/5: Adding Trino database connection..."
if python /app/docker/init_trino.py; then
    echo "  ✓ Trino connection added successfully"
else
    echo "  ⚠ Warning: Failed to add Trino connection via ORM, trying CLI fallback..."
    if /app/docker/add_trino_connection.sh; then
        echo "  ✓ Trino connection added successfully via CLI fallback"
    else
        echo "  ⚠ Warning: Failed to add Trino connection automatically"
        echo "  ℹ You can add it manually via Settings > Database Connections"
    fi
fi
echo

# Start Superset
echo "Step 5/5: Starting Superset web server..."
echo "=========================================="
echo "Superset will be available at:"
echo "  http://localhost:8088"
echo "  Username: admin"
echo "  Password: admin"
echo "=========================================="
echo

exec superset run -p 8088 -h 0.0.0.0
