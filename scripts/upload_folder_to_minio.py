#!/usr/bin/env python3
"""
Recursively upload a local folder into the MinIO bucket, preserving paths and
setting Content-Type so MinIO Console can preview text/csv-like files. Can also
retrofit Content-Type on existing objects based on their extensions.

Example:
  python scripts/upload_folder_to_minio.py --folder DataLake --bucket surimi-datalake
"""

import argparse
import mimetypes
from pathlib import Path
import re
import boto3
from botocore.exceptions import ClientError

# --- CONFIG DEFAULTS (override via CLI) ---
DEFAULT_ENDPOINT = "http://localhost:9000"
DEFAULT_ACCESS_KEY = "minioadmin"
DEFAULT_SECRET_KEY = "minioadmin"
DEFAULT_BUCKET = "raw"

mimetypes.add_type("text/csv", ".csv")
mimetypes.add_type("text/plain", ".txt")
mimetypes.add_type("text/plain", ".vsc")
mimetypes.add_type("text/tab-separated-values", ".tsv")
mimetypes.add_type("text/markdown", ".md")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/yaml", ".yaml")
mimetypes.add_type("text/yaml", ".yml")
mimetypes.add_type("text/plain", ".log")
mimetypes.add_type("text/plain", ".ini")
mimetypes.add_type("text/plain", ".cfg")
mimetypes.add_type("text/plain", ".conf")


def ensure_bucket(s3, bucket: str):
    try:
        s3.head_bucket(Bucket=bucket)
        return
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code not in ("NoSuchBucket", "404"):
            raise
    print(f"Bucket '{bucket}' not found. Creating it now...")
    s3.create_bucket(Bucket=bucket)


def guess_content_type(name: str | Path) -> str | None:
    candidate = name.name if isinstance(name, Path) else name
    mime, _ = mimetypes.guess_type(candidate.lower())
    return mime

def normalize_content_type(content_type: str | None) -> str | None:
    if not content_type:
        return None
    if content_type.startswith("text/") and "charset=" not in content_type:
        return f"{content_type}; charset=utf-8"
    return content_type


def normalize_folder_name(name: str) -> str:
    """Normalize folder names to avoid spaces/weird characters in object keys."""
    normalized = re.sub(r"\s+", "_", name.strip())
    normalized = re.sub(r"[^0-9A-Za-z._-]", "_", normalized)
    normalized = normalized.strip("_")
    return normalized or name


def normalize_prefix(prefix: str) -> str:
    parts = [normalize_folder_name(part) for part in prefix.strip("/").split("/") if part]
    return "/".join(parts)


def upload_folder(folder: Path, bucket: str, prefix: str, s3):
    root = folder.resolve()
    uploaded = 0
    for file_path in root.rglob("*"):
        if not file_path.is_file():
            continue
        # Skip hidden/metadata files like .DS_Store that should not go to the bucket.
        if any(part.startswith(".") for part in file_path.relative_to(root).parts):
            continue
        relative_parts = file_path.relative_to(root).parts
        *folders, filename = relative_parts
        normalized_folders = [normalize_folder_name(part) for part in folders]
        rel_path = "/".join(normalized_folders + [filename]) if normalized_folders else filename
        key = f"{prefix}/{rel_path}" if prefix else rel_path
        extra_args = {}
        content_type = normalize_content_type(guess_content_type(file_path))
        if content_type:
            extra_args["ContentType"] = content_type
        print(f"Uploading {file_path} -> s3://{bucket}/{key} (Content-Type: {content_type or 'default'})")
        upload_kwargs = {"ExtraArgs": extra_args} if extra_args else {}
        s3.upload_file(str(file_path), bucket, key, **upload_kwargs)
        uploaded += 1
    if uploaded == 0:
        print("No files uploaded (folder empty?).")
    else:
        print(f"Uploaded {uploaded} files to bucket '{bucket}'.")


def retrofit_content_types(bucket: str, prefix: str, s3):
    """Copy objects onto themselves to attach a better Content-Type based on extension."""
    paginator = s3.get_paginator("list_objects_v2")
    updated = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):
                continue
            content_type = normalize_content_type(guess_content_type(key))
            if not content_type:
                continue
            head = s3.head_object(Bucket=bucket, Key=key)
            current_ct = head.get("ContentType")
            if current_ct == content_type:
                continue

            extra_args = {
                "Bucket": bucket,
                "Key": key,
                "CopySource": {"Bucket": bucket, "Key": key},
                "ContentType": content_type,
                "MetadataDirective": "REPLACE",
                "Metadata": head.get("Metadata", {}),
            }
            # Preserve common headers when present.
            for header in ("CacheControl", "ContentDisposition", "ContentEncoding", "ContentLanguage", "Expires"):
                if header in head:
                    extra_args[header] = head[header]

            print(f"Retagging s3://{bucket}/{key} -> Content-Type: {content_type} (was {current_ct})")
            s3.copy_object(**extra_args)
            updated += 1
    print(f"Updated Content-Type on {updated} object(s).")


def main():
    parser = argparse.ArgumentParser(description="Upload a folder into a MinIO bucket (recursively).")
    parser.add_argument("--folder", help="Local folder to upload")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help="Target bucket name")
    parser.add_argument(
        "--prefix",
        default="",
        help="Optional key prefix inside the bucket (use --dest-folder as clearer alias)",
    )
    parser.add_argument(
        "--dest-folder",
        default="",
        help="Destination folder (prefix) inside the bucket; alias of --prefix",
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="MinIO endpoint URL")
    parser.add_argument("--access-key", default=DEFAULT_ACCESS_KEY, help="MinIO access key")
    parser.add_argument("--secret-key", default=DEFAULT_SECRET_KEY, help="MinIO secret key")
    parser.add_argument(
        "--fix-existing",
        action="store_true",
        help="Rewrite Content-Type on existing objects based on file extension (no download).",
    )
    args = parser.parse_args()

    s3 = boto3.client(
        "s3",
        endpoint_url=args.endpoint,
        aws_access_key_id=args.access_key,
        aws_secret_access_key=args.secret_key,
    )

    ensure_bucket(s3, args.bucket)

    if args.prefix and args.dest_folder and args.prefix != args.dest_folder:
        raise SystemExit("Choose either --prefix or --dest-folder (they refer to the same prefix).")

    prefix_value = args.dest_folder or args.prefix
    prefix = normalize_prefix(prefix_value)

    if args.fix_existing:
        retrofit_content_types(args.bucket, prefix, s3)

    if args.folder:
        folder = Path(args.folder)
        if not folder.exists() or not folder.is_dir():
            raise SystemExit(f"Folder not found or not a directory: {folder}")
        upload_folder(folder, args.bucket, prefix, s3)
    elif not args.fix_existing:
        raise SystemExit("Nothing to do: specify --folder to upload or --fix-existing to retag objects.")


if __name__ == "__main__":
    main()
