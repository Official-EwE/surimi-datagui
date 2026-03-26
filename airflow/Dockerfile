FROM apache/airflow:slim-2.11.0-python3.12

# Install additional Python packages needed by DAGs
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    python3-dev \
    libgdal-dev \
    gdal-bin \
    libgeos-dev \
    libproj-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements file as root
COPY --chown=airflow:root requirements.txt /tmp/requirements.txt

# Switch to airflow user
USER airflow

# Install geospatial packages first (order matters: GDAL → fiona → geopandas)
RUN pip install --no-cache-dir shapely pyproj \
    && pip install --no-cache-dir fiona \
    && pip install --no-cache-dir geopandas

# Install remaining Python packages
RUN pip install --no-cache-dir -r /tmp/requirements.txt
