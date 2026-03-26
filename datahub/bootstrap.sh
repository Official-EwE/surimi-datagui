#!/usr/bin/env bash
# Runs once at stack startup: waits for DataHub frontend, then bootstraps groups.
set -e

FRONTEND_URL="${DATAHUB_FRONTEND_URL:-http://datahub-frontend-react:9002}"
MAX_WAIT=120   # seconds

echo "=== DataHub bootstrap: waiting for frontend at ${FRONTEND_URL} ==="

python3 - <<'EOF'
import os, sys, time, urllib.request, urllib.error

url = os.environ.get("DATAHUB_FRONTEND_URL", "http://datahub-frontend-react:9002") + "/config"
max_wait = int(os.environ.get("DATAHUB_BOOTSTRAP_MAX_WAIT", "120"))
deadline = time.time() + max_wait

while time.time() < deadline:
    try:
        urllib.request.urlopen(url, timeout=5)
        print("Frontend is ready.")
        sys.exit(0)
    except Exception as e:
        print(f"  Not ready ({e}), retrying in 5s...")
        time.sleep(5)

print(f"ERROR: Frontend not ready after {max_wait}s.")
sys.exit(1)
EOF

echo "=== Running bootstrap_datahub_groups.py add-defaults ==="
python3 /scripts/bootstrap_datahub_groups.py add-defaults

echo "=== DataHub bootstrap complete ==="
