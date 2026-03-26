#!/bin/bash
# NUCLEAR OPTION: Complete DataHub reset with volume deletion
# This is the most thorough reset - removes all data and recreates from scratch

set -e  # Exit on error

echo "=========================================="
echo "⚠️  NUCLEAR DATAHUB RESET ⚠️"
echo "=========================================="
echo ""
echo "This will COMPLETELY DESTROY DataHub data:"
echo "  - Stop all DataHub services"
echo "  - Delete ONLY DataHub Docker volumes (safe for this project)"
echo "  - Recreate fresh DataHub environment"
echo ""
echo "🔴 THIS IS IRREVERSIBLE 🔴"
echo ""
read -p "Type 'DELETE EVERYTHING' to confirm: " confirm

if [ "$confirm" != "DELETE EVERYTHING" ]; then
    echo "Reset cancelled."
    exit 0
fi

echo ""
echo "Starting nuclear DataHub reset..."
echo ""

# Determine which compose file to use
COMPOSE_FILE=""
if [ -f "docker-compose.datahub.quickstart.yml" ]; then
    COMPOSE_FILE="-f docker-compose.datahub.quickstart.yml"
    echo "Using: docker-compose.datahub.quickstart.yml"
elif [ -f "docker-compose.yml" ]; then
    COMPOSE_FILE="-f docker-compose.yml"
    echo "Using: docker-compose.yml"
else
    echo "❌ No docker-compose file found!"
    exit 1
fi

# 1. Stop DataHub services
echo ""
echo "1/5 Stopping DataHub services..."
docker-compose $COMPOSE_FILE stop datahub-gms datahub-frontend-react datahub-actions elasticsearch neo4j broker zookeeper mysql 2>/dev/null
echo "  ✓ Services stopped"

# 2. Remove containers
echo "2/5 Removing containers..."
docker-compose $COMPOSE_FILE rm -f datahub-gms datahub-frontend-react datahub-actions elasticsearch neo4j broker zookeeper mysql 2>/dev/null
echo "  ✓ Containers removed"

# 3. Delete volumes - ONLY this project's DataHub volumes
echo "3/5 Deleting DataHub volumes (ONLY for this project)..."

# Get the actual project name from docker-compose
# Use 'docker-compose config' to get project name, not service names
PROJECT_NAME=$(docker-compose $COMPOSE_FILE config 2>/dev/null | grep -E "^name:" | awk '{print $2}' || basename "$(pwd)")

# If still empty, extract from actual running container names
if [ -z "$PROJECT_NAME" ] || [ "$PROJECT_NAME" = "." ]; then
    PROJECT_NAME=$(docker ps --format "{{.Names}}" | grep elasticsearch | head -1 | sed 's/-elasticsearch.*//' || echo "datahub")
fi

# List volumes that belong to THIS project only
echo "  Project name: $PROJECT_NAME"
# Match the actual volume names: surimi-datagui_esdata, surimi-datagui_neo4jdata, etc.
volumes_to_delete=$(docker volume ls --format "{{.Name}}" | grep -E "^${PROJECT_NAME}_(esdata|neo4jdata|broker|zkdata|zklogs|mysqldata)$" || echo "")

if [ -n "$volumes_to_delete" ]; then
    echo "  Volumes to delete:"
    echo "$volumes_to_delete" | while read vol; do
        echo "    - $vol"
    done

    echo "$volumes_to_delete" | while read vol; do
        docker volume rm -f "$vol" 2>/dev/null && echo "  ✓ Deleted: $vol" || echo "  ⚠️  Failed: $vol"
    done
else
    echo "  No project-specific DataHub volumes found"
fi

# 4. Recreate services
echo ""
echo "4/5 Recreating DataHub backend services..."
docker-compose $COMPOSE_FILE up -d mysql elasticsearch neo4j broker zookeeper 2>/dev/null
echo "  ✓ Backend services starting..."

echo ""
echo "5/5 Waiting for backends to initialize (60 seconds)..."
sleep 60

# Start DataHub services
echo "Starting DataHub application services..."
docker-compose $COMPOSE_FILE up -d datahub-gms datahub-frontend-react datahub-actions 2>/dev/null

echo ""
echo "Waiting for DataHub to fully start (60 seconds)..."
sleep 60

echo ""
echo "=========================================="
echo "NUCLEAR RESET COMPLETE"
echo "=========================================="
echo ""
echo "DataHub has been completely reset and recreated."
echo ""
echo "Check status:"
echo "  docker-compose ps | grep datahub"
echo ""
echo "DataHub UI: http://localhost:9002"
echo "Login: datahub / datahub"
echo ""
echo "First login may take 1-2 minutes to initialize."
