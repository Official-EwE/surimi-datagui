#!/usr/bin/env bash
set -euo pipefail

template="/etc/trino/catalog/hive.properties.template"
target="/etc/trino/catalog/hive.properties"

if [[ -f "$template" ]]; then
  s3_endpoint="${FS_S3A_ENDPOINT:-${S3_ENDPOINT:-}}"
  s3_access_key="${FS_S3A_ACCESS_KEY:-${S3_ACCESS_KEY:-}}"
  s3_secret_key="${FS_S3A_SECRET_KEY:-${S3_SECRET_KEY:-}}"
  s3_path_style="${FS_S3A_PATH_STYLE_ACCESS:-${S3_PATH_STYLE_ACCESS:-true}}"
  s3_region="${S3_REGION:-${AWS_REGION:-us-east-1}}"

  if [[ -z "$s3_endpoint" || -z "$s3_access_key" || -z "$s3_secret_key" ]]; then
    echo "Missing S3 config for hive.properties; check FS_S3A_* or S3_* env vars" >&2
  fi

  sed \
    -e "s|__S3_ENDPOINT__|${s3_endpoint}|g" \
    -e "s|__S3_REGION__|${s3_region}|g" \
    -e "s|__S3_PATH_STYLE_ACCESS__|${s3_path_style}|g" \
    -e "s|__S3_ACCESS_KEY__|${s3_access_key}|g" \
    -e "s|__S3_SECRET_KEY__|${s3_secret_key}|g" \
    "$template" > "$target"
fi

if [[ -x /usr/lib/trino/bin/run-trino ]]; then
  exec /usr/lib/trino/bin/run-trino
elif [[ -x /usr/bin/launcher ]]; then
  exec /usr/bin/launcher run
elif [[ -x /usr/lib/trino/bin/launcher ]]; then
  exec /usr/lib/trino/bin/launcher run
else
  echo "Unable to find Trino launcher binary" >&2
  exit 1
fi
