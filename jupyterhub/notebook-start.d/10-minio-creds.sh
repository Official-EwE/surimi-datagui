#!/bin/sh

credentials_path="${MINIO_CREDENTIALS_FILE:-/home/jovyan/.secrets/minio.env}"
credentials_dir="$(dirname "${credentials_path}")"
log_path="${credentials_dir}/minio_creds.log"

mkdir -p "${credentials_dir}" 2>/dev/null || true
chmod 700 "${credentials_dir}" 2>/dev/null || true
mkdir -p /home/jovyan/.local/share/jupyter/runtime 2>/dev/null || true
chmod 700 /home/jovyan/.local/share/jupyter/runtime 2>/dev/null || true
mkdir -p /home/jovyan/.ipython/profile_default 2>/dev/null || true
chmod 700 /home/jovyan/.ipython/profile_default 2>/dev/null || true

if [ -n "${MINIO_ACCESS_KEY:-}" ] && [ -n "${MINIO_SECRET_KEY:-}" ]; then
  umask 177
  {
    echo "MINIO_ACCESS_KEY=${MINIO_ACCESS_KEY}"
    echo "MINIO_SECRET_KEY=${MINIO_SECRET_KEY}"
  } > "${credentials_path}" 2>/dev/null || true
  chmod 600 "${credentials_path}" 2>/dev/null || true
else
  echo "Missing MINIO credentials in env at startup." >> "${log_path}" 2>/dev/null || true
fi

unset MINIO_ACCESS_KEY 2>/dev/null || true
unset MINIO_SECRET_KEY 2>/dev/null || true
