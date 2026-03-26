#!/usr/bin/env bash
set -euo pipefail

template="/opt/hive/conf/hive-site.xml.template"
target="/opt/hive/conf/hive-site.xml"
core_site_template="/opt/hadoop/conf/core-site.xml.template"
core_site_target="/opt/hadoop/conf/core-site.xml"

sed \
  -e "s|__METASTORE_CONNECTION_URL__|${METASTORE_CONNECTION_URL}|g" \
  -e "s|__METASTORE_CONNECTION_USER__|${METASTORE_CONNECTION_USER}|g" \
  -e "s|__METASTORE_CONNECTION_PASSWORD__|${METASTORE_CONNECTION_PASSWORD}|g" \
  "$template" > "$target"

if [[ -f "$core_site_template" ]]; then
  sed \
    -e "s|__FS_S3A_ENDPOINT__|${FS_S3A_ENDPOINT}|g" \
    -e "s|__FS_S3A_ACCESS_KEY__|${FS_S3A_ACCESS_KEY}|g" \
    -e "s|__FS_S3A_SECRET_KEY__|${FS_S3A_SECRET_KEY}|g" \
    -e "s|__FS_S3A_PATH_STYLE_ACCESS__|${FS_S3A_PATH_STYLE_ACCESS}|g" \
    -e "s|__FS_S3A_CONNECTION_SSL_ENABLED__|${FS_S3A_CONNECTION_SSL_ENABLED}|g" \
    "$core_site_template" > "$core_site_target"
fi

/opt/hive/bin/schematool \
  -dbType postgres \
  -url "$METASTORE_CONNECTION_URL" \
  -userName "$METASTORE_CONNECTION_USER" \
  -passWord "$METASTORE_CONNECTION_PASSWORD" \
  -initOrUpgradeSchema

exec /opt/hive/bin/hive --service metastore
