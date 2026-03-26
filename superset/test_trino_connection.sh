#!/bin/bash
# Test script to verify Trino connection in Superset

echo "=========================================="
echo "Testing Superset Trino Connection"
echo "=========================================="
echo

# Check if Superset container is running
if ! docker ps | grep -q superset; then
    echo "❌ Superset container is not running"
    echo "   Start it with: docker-compose up -d superset"
    exit 1
fi

echo "✓ Superset container is running"
echo

# Check if Trino container is running
if ! docker ps | grep -q trino; then
    echo "❌ Trino container is not running"
    echo "   Start it with: docker-compose up -d trino"
    exit 1
fi

echo "✓ Trino container is running"
echo

# Wait for Superset to be healthy
echo "Checking Superset health..."
max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if docker exec superset curl -sf http://localhost:8088/health > /dev/null 2>&1; then
        echo "✓ Superset is healthy"
        break
    fi
    attempt=$((attempt + 1))
    echo "  Waiting for Superset... ($attempt/$max_attempts)"
    sleep 2
done

if [ $attempt -eq $max_attempts ]; then
    echo "❌ Superset did not become healthy in time"
    exit 1
fi

echo

# Check if Trino connection exists in Superset
echo "Checking if Trino database connection exists..."
docker exec superset python /app/docker/init_trino.py

echo
echo "=========================================="
echo "Test Complete!"
echo "=========================================="
echo
echo "Next steps:"
echo "1. Open Superset at http://localhost:8088"
echo "2. Login with admin/admin"
echo "3. Go to SQL Lab > SQL Editor"
echo "4. Select 'Trino (Hive Catalog)' database"
echo "5. Run: SHOW TABLES FROM hive.tables;"
echo
