FROM apache/superset:latest

# Switch to root to ensure we have permissions for system tools
USER root

# Install system pip (if it's not present)
RUN apt-get update && apt-get install -y python3-pip libpq-dev

# Install the trino driver and psycopg2 into the Superset's virtual environment (venv)
RUN pip3 install --no-cache-dir --target /app/.venv/lib/python3.10/site-packages trino sqlalchemy-trino psycopg2-binary authlib

# Copy configuration files
COPY superset_config.py /app/docker/pythonpath_dev/superset_config.py
COPY init_trino.py /app/docker/init_trino.py
COPY add_trino_connection.sh /app/docker/add_trino_connection.sh
COPY docker-entrypoint.sh /app/docker/docker-entrypoint.sh

# Make scripts executable
RUN chmod +x /app/docker/docker-entrypoint.sh /app/docker/add_trino_connection.sh

# Fix permissions so the 'superset' user can access the new files
RUN chown -R superset:superset /app/.venv /app/docker

# Set environment variable to load custom config
ENV SUPERSET_CONFIG_PATH=/app/docker/pythonpath_dev/superset_config.py

# Switch back to the non-root user for security
USER superset

# Use custom entrypoint
ENTRYPOINT ["/app/docker/docker-entrypoint.sh"]