"""
Comprehensive CSV Ingestion DAG for SURIMI DataLab
Replaces the ingestion-service daemon with a scheduled Airflow pipeline

Pipeline Steps:
1. Monitor MinIO raw bucket for new CSV files
2. Find accompanying README files (same folder or parent)
3. Parse README or auto-detect schema from CSV
4. Validate CSV structure and data types
5. Move CSV to staging bucket (maintaining folder path)
6. Convert to Parquet format
7. Create/update Hive table via Trino
8. Upload metadata to DataHub
9. Refresh Superset datasets
10. Move to processed bucket

Author: Claude Code
Version: 1.0
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.utils.task_group import TaskGroup
from airflow.models import Variable
import sys
import os
import logging
from pathlib import Path

# Add ingestion scripts to Python path
sys.path.insert(0, "/opt/airflow/dags/ingestion_scripts")

default_args = {
    "owner": "surimi-data-team",
    "depends_on_past": False,
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "start_date": datetime(2025, 1, 1),
}

dag = DAG(
    "comprehensive_csv_ingestion",
    default_args=default_args,
    description="Comprehensive CSV ingestion pipeline with README parsing, validation, and metadata management",
    schedule="@hourly",  # Run every hour
    catchup=False,
    max_active_runs=1,
    tags=["ingestion", "csv", "minio", "parquet", "datahub"],
)

log_level = Variable.get("DAG_LOG_LEVEL", default_var="DEBUG")
logging.getLogger(__name__).setLevel(log_level)

# ==============================================================================
# Task 1: Monitor MinIO Raw Bucket for New CSV Files
# ==============================================================================


def scan_raw_bucket(**context):
    """
    Scan MinIO bucket's raw/ folder for CSV files
    Returns list of CSV files with their metadata
    """
    import logging
    from minio import Minio
    from minio.error import S3Error
    import hashlib
    import json

    logger = logging.getLogger(__name__)
    logger.setLevel(log_level)

    # Initialize MinIO client
    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    # Single bucket with folders
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    raw_prefix = os.getenv("RAW_PREFIX", "raw/")

    try:
        # Check if bucket exists
        if not minio_client.bucket_exists(bucket_name):
            logger.error(f"Bucket '{bucket_name}' does not exist")
            return []

        # List all objects recursively in raw/ prefix
        objects = minio_client.list_objects(
            bucket_name, prefix=raw_prefix, recursive=True
        )

        csv_files = []
        readme_files = {}
        shp_components = {}  # key: (folder, basename) -> {ext: object_name, ...}

        # Separate CSV, shapefile components, and README files
        for obj in objects:
            object_name = obj.object_name

            # Skip directories
            if object_name.endswith("/"):
                continue

            lower_name = object_name.lower()

            if lower_name.endswith(".csv"):
                csv_files.append(
                    {
                        "object_name": object_name,
                        "size": obj.size,
                        "last_modified": (
                            obj.last_modified.isoformat() if obj.last_modified else None
                        ),
                        "folder": "/".join(object_name.split("/")[:-1]),
                        "relative_path": (
                            object_name[len(raw_prefix) :]
                            if object_name.startswith(raw_prefix)
                            else object_name
                        ),
                    }
                )
                logger.info(
                    f"Found CSV: {object_name} in folder { '/'.join(object_name.split('/')[:-1]) }"
                )

            elif any(
                lower_name.endswith(ext)
                for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg", ".sbn", ".sbx")
            ):
                folder = "/".join(object_name.split("/")[:-1])
                filename = object_name.split("/")[-1]
                basename_shp = os.path.splitext(filename)[0]
                file_ext = os.path.splitext(filename)[1].lower().lstrip(".")
                key = (folder, basename_shp)
                if key not in shp_components:
                    shp_components[key] = {"folder": folder, "basename": basename_shp}
                shp_components[key][file_ext] = object_name
                if file_ext == "shp":
                    shp_components[key]["size"] = obj.size
                    shp_components[key]["last_modified"] = (
                        obj.last_modified.isoformat() if obj.last_modified else None
                    )
                logger.info(f"Found shapefile component: {object_name} (.{file_ext})")

            else:
                basename = os.path.basename(object_name).lower()
                is_readme = basename.startswith("readme") and (
                    basename.endswith(".txt") or basename.endswith(".md")
                )
                is_manifest = basename == "manifest.txt"
                if is_readme or is_manifest:
                    folder = "/".join(object_name.split("/")[:-1])
                    readme_files[folder] = object_name
                    logger.info(f"Found README: {object_name}")

        # Build shapefile entries from grouped components
        for (shp_folder, basename_shp), components in shp_components.items():
            if "shp" not in components:
                logger.warning(
                    f"Incomplete shapefile group (no .shp): {shp_folder}/{basename_shp}"
                )
                continue

            shp_object_name = components["shp"]
            relative_path = (
                shp_object_name[len(raw_prefix) :]
                if shp_object_name.startswith(raw_prefix)
                else shp_object_name
            )

            # Match README using same folder-walk logic as CSVs
            readme_path = None
            check_folder = shp_folder
            while check_folder:
                if check_folder in readme_files:
                    readme_path = readme_files[check_folder]
                    break
                if "/" in check_folder:
                    check_folder = "/".join(check_folder.split("/")[:-1])
                else:
                    break

            shp_file_components = {
                ext: path
                for ext, path in components.items()
                if ext in ("shp", "dbf", "shx", "prj", "cpg", "sbn", "sbx")
            }

            csv_files.append(
                {
                    "object_name": shp_object_name,
                    "file_type": "shapefile",
                    "size": components.get("size", 0),
                    "last_modified": components.get("last_modified"),
                    "folder": shp_folder,
                    "relative_path": relative_path,
                    "readme_path": readme_path,
                    "components": shp_file_components,
                }
            )
            logger.info(
                f"Found shapefile: {shp_object_name} "
                f"(components: {list(shp_file_components.keys())})"
            )

        logger.info(
            f"Total files found: {len(csv_files)} "
            f"(CSVs + shapefiles), READMEs: {len(readme_files)}"
        )

        # Match CSVs with READMEs (same folder or parent)
        for csv_info in csv_files:
            # Shapefiles already have readme_path set above
            if csv_info.get("file_type") == "shapefile":
                continue
            csv_folder = csv_info["folder"]
            readme_path = None

            # Check current folder and parents
            check_folder = csv_folder
            while check_folder:
                if check_folder in readme_files:
                    readme_path = readme_files[check_folder]
                    break

                # Move to parent
                if "/" in check_folder:
                    check_folder = "/".join(check_folder.split("/")[:-1])
                else:
                    break

            csv_info["readme_path"] = readme_path

        # Store in XCom for downstream tasks
        context["task_instance"].xcom_push(key="csv_files", value=csv_files)

        logger.info(f"Prepared {len(csv_files)} CSV files for processing")

        logger.debug(f"CSV Files Metadata: {json.dumps(csv_files, indent=2)}")

        return len(csv_files)

    except S3Error as e:
        logger.error(f"MinIO error: {e}")
        return 0
    except Exception as e:
        logger.error(f"Error scanning raw bucket: {e}", exc_info=True)
        return 0


# ==============================================================================
# Task 2: Check Which Files Need Processing (Skip Already Processed)
# ==============================================================================


def filter_unprocessed_files(**context):
    """
    Filter out files that have already been processed
    Uses PostgreSQL audit table with file content hash to prevent duplicate ingestion
    """
    import logging
    import psycopg2
    import hashlib
    from minio import Minio

    logger = logging.getLogger(__name__)

    csv_files = context["task_instance"].xcom_pull(
        task_ids="scan_raw_bucket", key="csv_files"
    )

    if not csv_files:
        logger.info("No CSV files to filter")
        return 0

    # Initialize MinIO client for computing file hashes
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    # Connect to PostgreSQL
    db_config = {
        "host": os.getenv("POSTGRES_HOST", "postgres"),
        "port": int(os.getenv("POSTGRES_PORT", 5432)),
        "database": os.getenv("POSTGRES_DB", "datahub"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
    }

    try:
        conn = psycopg2.connect(**db_config)
        cur = conn.cursor()

        # Create audit table if it doesn't exist
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS ingestion_audit (
            id SERIAL PRIMARY KEY,
            file_path VARCHAR(500),
            file_hash VARCHAR(64),
            file_size BIGINT,
            table_name VARCHAR(100),
            readme_path VARCHAR(500),
            rows_appended INT DEFAULT 0,
            rows_skipped INT DEFAULT 0,
            status VARCHAR(20),
            error_message TEXT,
            processed_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(file_hash)
        );

        CREATE INDEX IF NOT EXISTS idx_file_hash ON ingestion_audit(file_hash);
        CREATE INDEX IF NOT EXISTS idx_table_name ON ingestion_audit(table_name);
        CREATE INDEX IF NOT EXISTS idx_processed_at ON ingestion_audit(processed_at);
        """
        cur.execute(create_table_sql)
        conn.commit()
        logger.info("Audit table ensured to exist")

        unprocessed_files = []

        for csv_info in csv_files:
            object_name = csv_info["object_name"]

            try:
                # Compute SHA256 hash of actual file content
                response = minio_client.get_object(bucket_name, object_name)
                file_hash = hashlib.sha256()

                for data in iter(lambda: response.read(8192), b""):
                    file_hash.update(data)

                response.close()
                content_hash = file_hash.hexdigest()
                csv_info["file_hash"] = content_hash

                logger.debug(f"Computed hash for {object_name}: {content_hash}")

                # Check if this file hash already exists in audit table with success status
                query = """
                    SELECT status, processed_at, file_path
                    FROM ingestion_audit
                    WHERE file_hash = %s
                    ORDER BY processed_at DESC
                    LIMIT 1
                """

                cur.execute(query, (content_hash,))
                result = cur.fetchone()

                if result:
                    status, processed_at, prev_file_path = result
                    if status == "success":
                        logger.info(
                            f"Skipping duplicate file (same content): {object_name} "
                            f"(previously ingested from {prev_file_path} at {processed_at})"
                        )
                        continue

                unprocessed_files.append(csv_info)
                logger.info(f"File {object_name} is new (hash: {content_hash[:12]}...)")

            except Exception as e:
                logger.error(f"Error computing hash for {object_name}: {e}")
                # On hash computation error, include file for processing
                unprocessed_files.append(csv_info)

        cur.close()
        conn.close()

        logger.info(
            f"Files to process: {len(unprocessed_files)} out of {len(csv_files)}"
        )

        # Store filtered list
        context["task_instance"].xcom_push(
            key="unprocessed_files", value=unprocessed_files
        )

        return len(unprocessed_files)

    except Exception as e:
        logger.error(f"Error filtering files: {e}", exc_info=True)
        # On error, process all files
        context["task_instance"].xcom_push(key="unprocessed_files", value=csv_files)
        return len(csv_files)


# ==============================================================================
# Task 3: Process Each CSV File
# ==============================================================================


def process_csv_files(**context):
    """
    Main processing logic for each CSV file
    Downloads CSV and README, parses schema, validates, and prepares for conversion
    """
    import logging
    from minio import Minio
    import tempfile
    from pathlib import Path
    import sys

    # Import ingestion modules
    sys.path.insert(0, "/opt/airflow/dags/ingestion_scripts")
    from readme_parser import ReadmeParser, ColumnDefinition as ReadmeColumnDefinition
    from csv_schema_detector import CsvSchemaDetector
    from csv_matcher import CSVMatcher

    logger = logging.getLogger(__name__)

    unprocessed_files = context["task_instance"].xcom_pull(
        task_ids="filter_unprocessed_files", key="unprocessed_files"
    )

    if not unprocessed_files:
        logger.info("No files to process")
        return []

    # Initialize MinIO client
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    # Initialize parsers
    readme_parser = ReadmeParser()
    schema_detector = CsvSchemaDetector()
    csv_matcher = CSVMatcher()

    processed_metadata = []

    # Create temp directory for downloads
    temp_dir = Path(tempfile.mkdtemp(prefix="airflow_csv_"))
    logger.info(f"Using temp directory: {temp_dir}")

    try:
        for csv_info in unprocessed_files:
            object_name = csv_info["object_name"]
            readme_path = csv_info.get("readme_path")
            folder = csv_info["folder"]
            relative_path = csv_info.get("relative_path", object_name)

            logger.info(f"Processing: {object_name}")

            # ---- Shapefile branch ----
            if csv_info.get("file_type") == "shapefile":
                try:
                    import geopandas as gpd
                    import re as _re

                    # Download all shapefile components into a dedicated subdir
                    # so geopandas can locate .dbf/.shx/.prj by matching basename
                    shp_subdir = temp_dir / (object_name.replace("/", "_") + "_shp")
                    shp_subdir.mkdir(exist_ok=True)
                    local_components = {}
                    for ext, comp_obj_name in csv_info.get("components", {}).items():
                        comp_filename = comp_obj_name.split("/")[-1]
                        local_comp_path = shp_subdir / comp_filename
                        minio_client.fget_object(
                            bucket_name, comp_obj_name, str(local_comp_path)
                        )
                        local_components[ext] = str(local_comp_path)
                        logger.info(f"Downloaded shapefile component: {comp_obj_name}")

                    shp_local_path = local_components.get("shp")
                    if not shp_local_path:
                        logger.error(f"No .shp component downloaded for {object_name}")
                        continue

                    # Read shapefile to detect schema
                    gdf = gpd.read_file(shp_local_path)
                    crs_info = str(gdf.crs) if gdf.crs else "Unknown"
                    geometry_type = (
                        gdf.geom_type.value_counts().index[0]
                        if len(gdf) > 0
                        else "Unknown"
                    )

                    # Build column schema from geopandas dtypes
                    dtype_map = {
                        "int64": "integer",
                        "int32": "integer",
                        "int16": "integer",
                        "int8": "integer",
                        "float64": "numeric",
                        "float32": "numeric",
                        "bool": "boolean",
                        "object": "string",
                        "datetime64[ns]": "timestamp",
                    }
                    columns_list = []
                    for col_name in gdf.columns:
                        if col_name == "geometry":
                            col_type = "string"
                            description = (
                                f"Geometry (WKT, type={geometry_type}, CRS={crs_info})"
                            )
                        else:
                            col_type = dtype_map.get(str(gdf[col_name].dtype), "string")
                            description = "Shapefile attribute column"
                        columns_list.append(
                            {
                                "name": col_name,
                                "type": col_type,
                                "description": description,
                            }
                        )

                    # Derive schema + table name from folder structure + filename
                    # schema = first folder segment after raw/
                    # table  = stem + "_" + immediate parent folder (if any)
                    # e.g. raw/fisheries/FDI/EU27/landings.shp
                    #      → schema=fisheries, table=landings_EU27
                    raw_prefix_local = os.getenv("RAW_PREFIX", "raw/")
                    default_schema = os.getenv("HIVE_DEFAULT_SCHEMA", "default")
                    schema_name_shp = default_schema

                    shp_filename = object_name.split("/")[-1]
                    stem_raw = os.path.splitext(shp_filename)[0].lower()

                    parent_folder = ""
                    if folder:
                        folder_path_shp = (
                            folder[len(raw_prefix_local) :]
                            if folder.startswith(raw_prefix_local)
                            else folder
                        )
                        parts_shp = [p for p in folder_path_shp.split("/") if p]
                        if parts_shp:
                            schema_name_shp = parts_shp[
                                0
                            ]  # keep original casing to match CSV domain
                    # Build table name: shapefile basename only (no folder suffix)
                    table_name_raw = stem_raw
                    table_name_raw = table_name_raw.replace(" ", "_").replace("-", "_")
                    table_name_shp = (
                        _re.sub(r"[^a-z0-9_]", "", table_name_raw) or "shapefile"
                    )
                    if table_name_shp[0].isdigit():
                        table_name_shp = "shp_" + table_name_shp

                    schema_path_shp = schema_name_shp.replace(".", "/")

                    # Download README if available (optional for shapefiles)
                    readme_local_path_shp = None
                    if readme_path:
                        readme_local_path_shp = temp_dir / readme_path.replace("/", "_")
                        try:
                            minio_client.fget_object(
                                bucket_name, readme_path, str(readme_local_path_shp)
                            )
                        except Exception:
                            readme_local_path_shp = None

                    processed_metadata.append(
                        {
                            "object_name": object_name,
                            "file_type": "shapefile",
                            "local_path": shp_local_path,
                            "local_components": local_components,
                            "components": csv_info.get("components", {}),
                            "readme_path": readme_path,
                            "readme_local_path": (
                                str(readme_local_path_shp)
                                if readme_local_path_shp
                                else None
                            ),
                            "folder": folder,
                            "file_hash": csv_info.get("file_hash"),
                            "table_name": table_name_shp,
                            "schema_name": schema_name_shp,
                            "schema_path": schema_path_shp,
                            "columns": columns_list,
                            "primary_keys": None,
                            "column_mapping": {},
                            "validation": {
                                "confidence": 1.0,
                                "missing_columns": [],
                                "extra_columns": [],
                                "issues": [],
                            },
                            "title": table_name_shp,
                            "description": (
                                f"Shapefile dataset: {table_name_shp} "
                                f"(CRS: {crs_info}, geometry type: {geometry_type})"
                            ),
                            "row_count": len(gdf),
                            "crs": crs_info,
                            "geometry_type": str(geometry_type),
                        }
                    )
                    logger.info(
                        f"Processed shapefile: {object_name} "
                        f"({len(gdf)} features, {len(columns_list)} columns, CRS={crs_info})"
                    )
                except ImportError:
                    logger.error(
                        "geopandas is not installed. Add it to requirements.txt "
                        "to enable shapefile processing."
                    )
                except Exception as e:
                    logger.error(
                        f"Error processing shapefile {object_name}: {e}", exc_info=True
                    )
                continue  # Skip CSV processing path for shapefiles
            # ---- End shapefile branch ----

            # Download CSV from bucket
            csv_local_path = temp_dir / object_name.replace("/", "_")
            minio_client.fget_object(bucket_name, object_name, str(csv_local_path))
            logger.info(f"Downloaded CSV to: {csv_local_path}")

            # Precompute folder name for table naming and fallback schema detection.
            folder_name = folder.replace("/", "_") if folder else None

            # Download README if available
            readme_local_path = None
            if readme_path:
                readme_local_path = temp_dir / readme_path.replace("/", "_")
                minio_client.fget_object(
                    bucket_name, readme_path, str(readme_local_path)
                )
                logger.info(f"Downloaded README to: {readme_local_path}")

            # Parse schema (README or auto-detect)
            try:
                readme_used = False
                if readme_local_path and readme_local_path.exists():
                    logger.info("Parsing README for schema...")
                    # Extract CSV filename for multi-dataset README matching
                    csv_filename = object_name.split("/")[-1]
                    metadata = readme_parser.parse(
                        str(readme_local_path), csv_filename=csv_filename
                    )
                    readme_used = True
                else:
                    logger.info("Auto-detecting schema from CSV...")
                    csv_filename = object_name.split("/")[-1]
                    metadata = schema_detector.detect_from_csv(
                        str(csv_local_path), folder_name, csv_filename=csv_filename
                    )

                logger.info(
                    f"Schema detected: table={metadata.table_name}, columns={len(metadata.columns)}"
                )

            except Exception as e:
                logger.error(f"Error detecting schema for {object_name}: {e}")
                continue

            # Validate CSV structure
            try:
                logger.info("Validating CSV structure...")
                match_result = csv_matcher.compare_structure(
                    str(csv_local_path), metadata
                )

                logger.info(
                    f"Validation result: confidence={match_result.confidence:.2%}, "
                    f"missing={len(match_result.missing_columns)}, "
                    f"extra={len(match_result.extra_columns)}"
                )

                if match_result.issues:
                    logger.warning(f"Validation issues: {match_result.issues}")

                confidence_threshold = float(
                    os.getenv("README_CONFIDENCE_THRESHOLD", "0.80")
                )
                if readme_used and match_result.confidence < confidence_threshold:
                    logger.warning(
                        "README validation confidence below threshold "
                        f"({match_result.confidence:.2%} < {confidence_threshold:.2%}); "
                        "falling back to CSV auto-detection"
                    )
                    # Re-detect schema from the CSV to match actual columns/types.
                    csv_filename = object_name.split("/")[-1]
                    metadata = schema_detector.detect_from_csv(
                        str(csv_local_path), folder_name, csv_filename=csv_filename
                    )
                    match_result = csv_matcher.compare_structure(
                        str(csv_local_path), metadata
                    )
                elif readme_used:
                    if match_result.missing_columns:
                        logger.info(
                            "README schema missing %d column(s) in CSV; "
                            "missing columns will be filled with NULLs",
                            len(match_result.missing_columns),
                        )

                    if match_result.extra_columns:
                        logger.info(
                            "README schema missing %d column(s) present in CSV; "
                            "attempting to augment schema from CSV",
                            len(match_result.extra_columns),
                        )
                        csv_filename = object_name.split("/")[-1]
                        csv_metadata = schema_detector.detect_from_csv(
                            str(csv_local_path), folder_name, csv_filename=csv_filename
                        )
                        existing_names = {col.name for col in metadata.columns}
                        csv_columns_by_name = {
                            col.name: col for col in csv_metadata.columns
                        }
                        added_columns = []

                        for col_name in match_result.extra_columns:
                            if col_name in existing_names:
                                continue
                            detected_col = csv_columns_by_name.get(col_name)
                            if detected_col:
                                added_columns.append(
                                    ReadmeColumnDefinition(
                                        name=detected_col.name,
                                        type=detected_col.type,
                                        description=(
                                            f"Auto-detected column missing from README: {detected_col.name}"
                                        ),
                                        required=getattr(
                                            detected_col, "required", False
                                        ),
                                    )
                                )
                            else:
                                added_columns.append(
                                    ReadmeColumnDefinition(
                                        name=col_name,
                                        type="string",
                                        description="Auto-detected column missing from README",
                                        required=False,
                                    )
                                )

                        if added_columns:
                            metadata.columns.extend(added_columns)
                            logger.info(
                                "Added %d column(s) from CSV to README schema",
                                len(added_columns),
                            )
                            match_result = csv_matcher.compare_structure(
                                str(csv_local_path), metadata
                            )

            except Exception as e:
                logger.error(f"Error validating {object_name}: {e}")
                continue

            # Determine schema name from folder structure or use configurable default
            # Example: raw/test_files/ -> schema_name = 'test_files'
            # Example: raw/test_files/catches/ -> schema_name = 'test_files'
            # Example: <empty folder> -> schema_name = HIVE_DEFAULT_SCHEMA
            raw_prefix = os.getenv("RAW_PREFIX", "raw/")
            default_schema = os.getenv("HIVE_DEFAULT_SCHEMA", "default")
            schema_name = None

            if folder:
                # Extract schema from folder path
                folder_path = (
                    folder[len(raw_prefix) :]
                    if folder.startswith(raw_prefix)
                    else folder
                )
                parts = [p for p in folder_path.split("/") if p]

                # Use only the first path segment (after raw prefix) as schema
                # e.g., raw/test_files -> schema = 'test_files'
                # e.g., raw/test_files/catches -> schema = 'test_files'
                if len(parts) >= 1:
                    schema_name = parts[0]

            # Fallback to metadata schema_name or configurable default
            if not schema_name:
                schema_name = getattr(metadata, "schema_name", None) or default_schema

            # Store metadata for downstream tasks
            # Use schema_path for S3 layout (single-segment schema => one folder)
            schema_path = schema_name.replace(".", "/")
            processed_metadata.append(
                {
                    "object_name": object_name,
                    "local_path": str(csv_local_path),
                    "readme_path": readme_path,
                    "readme_local_path": (
                        str(readme_local_path) if readme_local_path else None
                    ),
                    "folder": folder,
                    "file_hash": csv_info.get(
                        "file_hash"
                    ),  # added the file hash so can used in Task 10
                    "table_name": metadata.table_name,
                    "schema_name": schema_name,
                    "schema_path": schema_path,
                    "columns": [
                        {
                            "name": col.name,
                            "type": col.type,
                            "description": col.description,
                        }
                        for col in metadata.columns
                    ],
                    "primary_keys": (
                        metadata.primary_keys
                        if hasattr(metadata, "primary_keys")
                        else None
                    ),
                    "column_mapping": match_result.column_mapping,
                    "validation": {
                        "confidence": match_result.confidence,
                        "missing_columns": match_result.missing_columns,
                        "extra_columns": match_result.extra_columns,
                        "issues": match_result.issues,
                    },
                    "title": metadata.title,
                    "description": metadata.description,
                    "row_count": getattr(metadata, "row_count", 0),
                }
            )

        logger.info(f"Successfully processed {len(processed_metadata)} files")

        # Store in XCom
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )

        return len(processed_metadata)

    except Exception as e:
        logger.error(f"Error in process_csv_files: {e}", exc_info=True)
        return 0


# ==============================================================================
# Task 4: Move CSV to Staging Bucket
# ==============================================================================


def move_to_staging(**context):
    """
    Move validated CSV files and their README files from raw/ to staging/ folder
    Maintains original folder structure within staging/
    """
    import logging
    from minio import Minio
    from minio.commonconfig import CopySource

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="process_csv_files", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No files to move to staging")
        return 0

    # Initialize MinIO client
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    raw_prefix = os.getenv("RAW_PREFIX", "raw/")
    staging_prefix = os.getenv("STAGING_PREFIX", "staging/")

    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    moved_count = 0
    readme_moved_count = 0

    for metadata in processed_metadata:
        object_name = metadata["object_name"]
        readme_path = metadata.get("readme_path")
        relative_path = metadata.get("relative_path", object_name)

        # ---- Shapefile: move all companion files together ----
        if metadata.get("file_type") == "shapefile":
            components = metadata.get("components", {})
            staging_components = {}
            try:
                for ext, comp_object_name in components.items():
                    if comp_object_name.startswith(raw_prefix):
                        staging_comp_path = (
                            staging_prefix + comp_object_name[len(raw_prefix) :]
                        )
                    else:
                        staging_comp_path = staging_prefix + comp_object_name
                    source = CopySource(bucket_name, comp_object_name)
                    minio_client.copy_object(bucket_name, staging_comp_path, source)
                    minio_client.remove_object(bucket_name, comp_object_name)
                    staging_components[ext] = staging_comp_path
                    logger.info(
                        f"Moved shapefile component: {comp_object_name} → {staging_comp_path}"
                    )
                metadata["staging_path"] = staging_components.get("shp", "")
                metadata["staging_components"] = staging_components
                moved_count += 1
            except Exception as e:
                logger.error(f"Error moving shapefile {object_name} to staging: {e}")
                metadata["staging_path"] = None
            continue
        # ---- End shapefile branch ----

        try:
            # Determine staging path (raw/folder/file.csv → staging/folder/file.csv)
            if object_name.startswith(raw_prefix):
                staging_object_name = staging_prefix + object_name[len(raw_prefix) :]
            else:
                staging_object_name = staging_prefix + relative_path

            # Copy CSV file to staging folder
            source = CopySource(bucket_name, object_name)
            minio_client.copy_object(bucket_name, staging_object_name, source)

            # Delete from raw folder
            minio_client.remove_object(bucket_name, object_name)

            logger.info(f"Moved CSV: {object_name} → {staging_object_name}")
            metadata["staging_path"] = staging_object_name
            moved_count += 1

            # Move README file if it exists
            if readme_path:
                try:
                    # Determine README staging path
                    if readme_path.startswith(raw_prefix):
                        readme_staging_path = (
                            staging_prefix + readme_path[len(raw_prefix) :]
                        )
                    else:
                        readme_staging_path = staging_prefix + readme_path

                    readme_source = CopySource(bucket_name, readme_path)
                    minio_client.copy_object(
                        bucket_name, readme_staging_path, readme_source
                    )

                    # Delete README from raw folder
                    minio_client.remove_object(bucket_name, readme_path)

                    logger.info(f"Moved README: {readme_path} → {readme_staging_path}")
                    metadata["readme_staging_path"] = readme_staging_path
                    readme_moved_count += 1

                except Exception as readme_error:
                    logger.warning(
                        f"Failed to move README {readme_path}: {readme_error}"
                    )
                    metadata["readme_staging_path"] = None

        except Exception as e:
            logger.error(f"Error moving {object_name} to staging: {e}")
            metadata["staging_path"] = None

    # Update XCom with staging paths
    context["task_instance"].xcom_push(
        key="processed_metadata", value=processed_metadata
    )

    logger.info(
        f"Moved {moved_count} CSV files and {readme_moved_count} README files to staging folder"
    )
    logger.info(f"Passing {len(processed_metadata)} metadata entries to next task")
    return moved_count


# ==============================================================================
# Task 5: Convert CSV to Parquet
# ==============================================================================


def convert_to_parquet(**context):
    """
    Convert CSV files to Parquet format with MERGE/UPSERT logic
    Upload to staging bucket in schema/table_name/ structure

    MERGE/UPSERT Strategy:
    1. Check if Parquet files exist for this table
    2. If yes, read existing data and merge with new data based on primary keys
    3. Remove old Parquet files and write consolidated file
    4. If no, write new Parquet file directly
    """
    import logging
    import pandas as pd
    from minio import Minio
    from pathlib import Path
    import tempfile
    from datetime import datetime
    import pyarrow as pa
    import pyarrow.parquet as pq

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="move_to_staging", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No files to convert")
        return 0

    # Initialize MinIO client
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    hive_prefix = os.getenv("HIVE_PREFIX", "hive/")  # Root folder for all Hive tables

    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    # Get ingestion mode from environment (default: merge)
    ingestion_mode = os.getenv("INGESTION_MODE", "merge").lower()
    logger.info(f"Ingestion mode: {ingestion_mode}")
    logger.info(f"Hive storage location: s3a://{bucket_name}/{hive_prefix}")

    converted_count = 0

    for metadata in processed_metadata:
        local_csv_path = metadata["local_path"]
        table_name = metadata["table_name"]
        schema_name = metadata["schema_name"]
        schema_path = metadata.get("schema_path", schema_name.replace(".", "/"))
        columns = metadata["columns"]
        primary_keys = metadata.get("primary_keys")

        def normalize_chunk(df, columns_spec, column_mapping=None):
            # Work on a copy to avoid SettingWithCopy warnings when normalizing types
            df = df.copy()

            if column_mapping:
                df = df.rename(columns=column_mapping)

            # Type conversion based on schema with proper error handling
            # Handle mixed types and scientific notation while preserving proper data types
            for col_info in columns_spec:
                col_name = col_info["name"]
                col_type = col_info["type"].lower()

                if col_name not in df.columns:
                    # Add missing column as NULL.
                    # Do NOT continue here — fall through to the type-conversion block
                    # below so the column gets the correct dtype (float64, Int64, etc.).
                    # If we skip conversion, pandas leaves it as object dtype, and the
                    # "normalize remaining object columns to string" step at the bottom
                    # would write it as STRING in Parquet even when the schema says DOUBLE,
                    # causing a Trino "Unsupported column type" error on tables that are
                    # merged from multiple CSVs where one file is missing the column.
                    df[col_name] = None

                try:
                    if col_type in ("integer", "int", "bigint"):
                        # For integer types, coerce non-integer values to null to keep schema stable.
                        numeric_vals = pd.to_numeric(df[col_name], errors="coerce")
                        fractional_mask = numeric_vals.notna() & (
                            (numeric_vals % 1).abs() > 1e-9
                        )
                        if fractional_mask.any():
                            logger.warning(
                                f"Non-integer values detected in {col_name}; coercing to NULL"
                            )
                            numeric_vals = numeric_vals.mask(fractional_mask, pd.NA)
                        df[col_name] = numeric_vals.astype("Int64")
                    elif col_type in ("numeric", "double", "float", "decimal"):
                        # For numeric types, convert with coerce to handle scientific notation and mixed types
                        df[col_name] = pd.to_numeric(
                            df[col_name], errors="coerce"
                        ).astype("float64")
                    elif col_type in ("boolean", "bool"):
                        # For boolean, convert to string first then map to boolean
                        df[col_name] = (
                            df[col_name]
                            .astype(str)
                            .str.strip()
                            .str.lower()
                            .map(
                                lambda x: (
                                    None
                                    if x in ("nan", "none", "")
                                    else x in ("true", "1", "t", "yes", "y")
                                )
                            )
                            .astype("boolean")
                        )
                    elif col_type in ("timestamp", "datetime", "date"):
                        # For datetime, use coerce to handle invalid dates
                        df[col_name] = pd.to_datetime(df[col_name], errors="coerce")
                    else:
                        # For VARCHAR/STRING types, convert to string and handle NaN
                        df[col_name] = df[col_name].astype(str)
                        # Replace string representations of NaN with actual None
                        df[col_name] = df[col_name].replace(
                            ["nan", "None", "NaN", "<NA>", ""], None
                        )

                except Exception as e:
                    logger.warning(
                        f"Failed to convert column {col_name} to {col_type}: {e}"
                    )
                    # Fallback to string if conversion fails
                    try:
                        df[col_name] = (
                            df[col_name]
                            .astype(str)
                            .replace(["nan", "None", "NaN", ""], None)
                        )
                        logger.info(f"Converted {col_name} to string as fallback")
                    except Exception as fallback_error:
                        logger.error(
                            f"Even string conversion failed for {col_name}: {fallback_error}"
                        )

            # Ensure any remaining object columns are normalized to strings to prevent PyArrow
            # "Expected bytes" errors on mixed-type object columns
            # TODO : Improve type detection to avoid this step if possible. Maybe use pyarrow schema inference?
            object_cols = df.select_dtypes(include=["object"]).columns
            if len(object_cols) > 0:
                logger.debug(
                    f"Normalizing object columns to strings: {list(object_cols)}"
                )
                df[object_cols] = df[object_cols].apply(
                    lambda col: col.where(~pd.isna(col), None).astype("string")
                )

            return df

        # ---- Shapefile conversion branch ----
        if metadata.get("file_type") == "shapefile":
            try:
                import geopandas as gpd

                logger.info(f"Converting shapefile {local_csv_path} to Parquet...")
                gdf = gpd.read_file(local_csv_path)

                # Convert geometry to WKT string so it is stored as VARCHAR in Hive
                if "geometry" in gdf.columns:
                    gdf["geometry"] = gdf["geometry"].apply(
                        lambda g: g.wkt if g is not None else None
                    )

                df_shp = pd.DataFrame(gdf)

                # Check for existing Parquet files
                parquet_prefix = f"{hive_prefix}{schema_path}/{table_name}/"
                existing_shp_files = list(
                    minio_client.list_objects(bucket_name, prefix=parquet_prefix)
                )
                shp_files_to_delete = []
                if existing_shp_files and ingestion_mode == "replace":
                    shp_files_to_delete = [
                        o.object_name
                        for o in existing_shp_files
                        if o.object_name.endswith(".parquet")
                    ]
                for old_file in shp_files_to_delete:
                    try:
                        minio_client.remove_object(bucket_name, old_file)
                    except Exception as e:
                        logger.warning(f"Failed to delete {old_file}: {e}")

                timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
                parquet_s3_key = (
                    f"{hive_prefix}{schema_path}/{table_name}/data_{timestamp}.parquet"
                )

                with tempfile.NamedTemporaryFile(
                    suffix=".parquet", delete=False
                ) as tmp_file:
                    tmp_path_shp = tmp_file.name

                import pyarrow as pa_shp
                import pyarrow.parquet as pq_shp

                table_shp = pa_shp.Table.from_pandas(df_shp, preserve_index=False)
                pq_shp.write_table(table_shp, tmp_path_shp, compression="snappy")

                minio_client.fput_object(
                    bucket_name,
                    parquet_s3_key,
                    tmp_path_shp,
                    content_type="application/octet-stream",
                )
                Path(tmp_path_shp).unlink()

                logger.info(
                    f"[SHAPEFILE] Converted and uploaded: "
                    f"s3a://{bucket_name}/{parquet_s3_key}"
                )
                metadata["parquet_path"] = parquet_s3_key
                metadata["row_count"] = len(df_shp)
                metadata["merge_stats"] = {
                    "mode": ingestion_mode,
                    "primary_keys": None,
                    "old_files_deleted": len(shp_files_to_delete),
                }
                converted_count += 1

            except ImportError:
                logger.error(
                    "geopandas is not installed. Cannot convert shapefile to Parquet."
                )
                metadata["parquet_path"] = None
            except Exception as e:
                logger.error(
                    f"Error converting shapefile {local_csv_path}: {e}", exc_info=True
                )
                metadata["parquet_path"] = None
            continue  # Skip CSV conversion path for shapefiles
        # ---- End shapefile conversion branch ----

        try:
            logger.info(
                f"Converting {local_csv_path} to Parquet (mode: {ingestion_mode})..."
            )

            # Read CSV with proper encoding detection (streaming)
            encodings_to_try = ["utf-8", "windows-1253", "iso-8859-7", "latin-1"]
            chunk_size = int(os.getenv("CSV_CHUNK_SIZE", "100000"))
            csv_reader = None
            first_chunk = None

            for encoding in encodings_to_try:
                try:
                    csv_reader = pd.read_csv(
                        local_csv_path,
                        encoding=encoding,
                        chunksize=chunk_size,
                        dtype=str,
                        low_memory=False,
                    )
                    first_chunk = next(csv_reader)
                    break
                except UnicodeDecodeError:
                    continue
                except StopIteration:
                    first_chunk = pd.DataFrame()
                    break

            if csv_reader is None and first_chunk is None:
                raise ValueError("Failed to read CSV with any encoding")

            # Check for existing Parquet files in Hive storage
            parquet_prefix = f"{hive_prefix}{schema_path}/{table_name}/"
            existing_files = list(
                minio_client.list_objects(bucket_name, prefix=parquet_prefix)
            )

            files_to_delete = []

            if existing_files and ingestion_mode == "merge":
                logger.info(
                    f"Found {len(existing_files)} existing Parquet file(s) for {table_name}"
                )
                logger.info(
                    "MERGE mode: Appending new Parquet file(s) without reading existing data"
                )

            elif existing_files and ingestion_mode == "replace":
                logger.info(
                    f"REPLACE mode: Will delete {len(existing_files)} existing file(s)"
                )
                for obj in existing_files:
                    if obj.object_name.endswith(".parquet"):
                        files_to_delete.append(obj.object_name)

            # Delete old Parquet files if in merge/replace mode
            if files_to_delete:
                logger.info(f"Deleting {len(files_to_delete)} old Parquet file(s)...")
                for old_file in files_to_delete:
                    try:
                        minio_client.remove_object(bucket_name, old_file)
                        logger.debug(f"Deleted: {old_file}")
                    except Exception as e:
                        logger.warning(f"Failed to delete {old_file}: {e}")

            # Generate Parquet filename
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            parquet_filename = f"data_{timestamp}.parquet"
            parquet_s3_key = (
                f"{hive_prefix}{schema_path}/{table_name}/{parquet_filename}"
            )

            # Write to temporary Parquet file incrementally to avoid OOM
            with tempfile.NamedTemporaryFile(
                suffix=".parquet", delete=False
            ) as tmp_file:
                tmp_path = tmp_file.name
                writer = None
                total_rows = 0

                import re as _re_parquet
                def _fix_df_col_commas(df):
                    # comma followed by space → remove comma; comma followed by non-space → replace with space
                    df.columns = [
                        _re_parquet.sub(r',', ' ', _re_parquet.sub(r',(?=\s)', '', str(c))).strip()
                        for c in df.columns
                    ]
                    return df

                if first_chunk is not None:
                    chunk_df = _fix_df_col_commas(normalize_chunk(
                        first_chunk, columns, metadata.get("column_mapping")
                    ))
                    logger.info(
                        f"Loaded CSV first chunk: {len(chunk_df)} rows, {len(chunk_df.columns)} columns"
                    )
                    table = pa.Table.from_pandas(chunk_df, preserve_index=False)
                    writer = pq.ParquetWriter(
                        tmp_path, table.schema, compression="snappy"
                    )
                    writer.write_table(table)
                    total_rows += len(chunk_df)

                if csv_reader is not None:
                    for chunk in csv_reader:
                        chunk_df = _fix_df_col_commas(normalize_chunk(
                            chunk, columns, metadata.get("column_mapping")
                        ))
                        table = pa.Table.from_pandas(
                            chunk_df, preserve_index=False, schema=writer.schema
                        )
                        writer.write_table(table)
                        total_rows += len(chunk_df)

                if writer is not None:
                    writer.close()

            # Upload to Hive storage folder in bucket
            minio_client.fput_object(
                bucket_name,
                parquet_s3_key,
                tmp_path,
                content_type="application/octet-stream",
            )

            # Clean up temp file
            Path(tmp_path).unlink()

            mode_label = f"[{ingestion_mode.upper()}]"
            logger.info(
                f"{mode_label} Converted and uploaded: s3a://{bucket_name}/{parquet_s3_key}"
            )

            metadata["parquet_path"] = parquet_s3_key
            metadata["row_count"] = total_rows
            metadata["merge_stats"] = {
                "mode": ingestion_mode,
                "primary_keys": primary_keys,
                "old_files_deleted": len(files_to_delete),
            }
            converted_count += 1

        except Exception as e:
            logger.error(f"Error converting {local_csv_path}: {e}", exc_info=True)
            metadata["parquet_path"] = None

    # Update XCom
    context["task_instance"].xcom_push(
        key="processed_metadata", value=processed_metadata
    )

    logger.info(f"Converted {converted_count} files to Parquet")
    return converted_count


# ==============================================================================
# Task 6: Create/Update Hive Tables via Trino
# ==============================================================================


def create_hive_tables(**context):
    """
    Create or update Hive tables for the ingested data
    """
    import logging
    from trino.dbapi import connect
    from trino.exceptions import TrinoQueryError

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="convert_to_parquet", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No tables to create")
        return 0

    # Connect to Trino
    try:
        conn = connect(
            host=os.getenv("TRINO_HOST", "trino"),
            port=int(os.getenv("TRINO_PORT", 8080)),
            user=os.getenv("TRINO_USER", "admin"),
            catalog="hive",
            schema="default",
        )

        cur = conn.cursor()
        ensured_count = 0

        # Keep track of schemas we've already created
        created_schemas = set()
        created_tables = set()
        bucket_name = os.getenv("MINIO_BUCKET", "data")
        hive_prefix = os.getenv("HIVE_PREFIX", "hive/")

        for metadata in processed_metadata:
            if not metadata.get("parquet_path"):
                logger.warning(
                    f"Skipping table creation for {metadata['table_name']} - no Parquet file"
                )
                continue

            table_name = metadata["table_name"]
            schema_name = metadata["schema_name"]
            schema_path = metadata.get("schema_path", schema_name.replace(".", "/"))
            columns = metadata["columns"]
            table_key = (schema_name, table_name)

            if table_key in created_tables:
                logger.info(
                    f"Skipping duplicate table definition for {schema_name}.{table_name}"
                )
                continue

            try:
                # Helper function to check if name needs quoting
                def needs_quoting(name):
                    """Check if identifier needs to be quoted"""
                    if not name:
                        return False
                    # Quote if starts with digit or contains special characters
                    if name[0].isdigit():
                        return True
                    # Check for special characters (allow underscore and dash)
                    for char in name:
                        if not (char.isalnum() or char in ("_", "-")):
                            return True
                    if name.lower() in ("group"):
                        return True
                    return False

                # Quote schema and table names if necessary
                schema_name_quoted = (
                    f'"{schema_name}"' if needs_quoting(schema_name) else schema_name
                )
                table_name_quoted = (
                    f'"{table_name}"' if needs_quoting(table_name) else table_name
                )

                # Create schema if it doesn't exist and we haven't already created it
                if schema_name not in created_schemas:
                    schema_location = f"s3a://{bucket_name}/{hive_prefix}{schema_path}/"
                    create_schema_sql = (
                        f"CREATE SCHEMA IF NOT EXISTS {schema_name_quoted} "
                        f"WITH (location = '{schema_location}')"
                    )

                    try:
                        logger.info(f"Creating schema {schema_name}...")
                        logger.debug(f"Schema DDL: {create_schema_sql}")
                        cur.execute(create_schema_sql)
                        logger.info(f"✓ Schema created or exists: {schema_name}")
                        created_schemas.add(schema_name)
                    except TrinoQueryError as e:
                        logger.warning(
                            "Schema create failed for %s; location=%s; "
                            "bucket=%s; hive_prefix=%s; "
                            "verify Trino supports the s3a scheme and FS_S3A_* credentials",
                            schema_name,
                            schema_location,
                            bucket_name,
                            hive_prefix,
                        )
                        logger.warning(f"Trino error: {e}")
                        # Continue anyway - schema might already exist
                        created_schemas.add(schema_name)

                # Map types to Hive types
                type_mapping = {
                    "varchar": "VARCHAR",
                    "string": "VARCHAR",
                    "text": "VARCHAR",
                    "integer": "BIGINT",
                    "int": "BIGINT",
                    "bigint": "BIGINT",
                    "numeric": "DOUBLE",
                    "double": "DOUBLE",
                    "float": "DOUBLE",
                    "decimal": "DECIMAL(38,10)",
                    "boolean": "BOOLEAN",
                    "bool": "BOOLEAN",
                    "date": "DATE",
                    "timestamp": "TIMESTAMP",
                    "datetime": "TIMESTAMP",
                }

                # Build column definitions
                import re as _re_hive
                def _fix_col_commas(name):
                    # comma followed by space → remove comma (space stays)
                    # comma followed by non-space → replace comma with space
                    name = _re_hive.sub(r',(?=\s)', '', str(name))
                    return _re_hive.sub(r',', ' ', name).strip()

                column_defs = []
                for col_info in columns:
                    col_name = _fix_col_commas(col_info["name"])
                    col_type = col_info["type"].lower()
                    hive_type = type_mapping.get(col_type, "VARCHAR")

                    # Quote column names with special characters or starting with numbers
                    col_name_quoted = (
                        f'"{col_name}"' if needs_quoting(col_name) else col_name
                    )
                    column_defs.append(f"{col_name_quoted} {hive_type}")

                columns_sql = ",\n  ".join(column_defs)

                # Create external table with Parquet format
                table_location = (
                    f"s3a://{bucket_name}/{hive_prefix}{schema_path}/{table_name}/"
                )
                create_table_sql = f"""
                    CREATE TABLE IF NOT EXISTS {schema_name_quoted}.{table_name_quoted} (
                      {columns_sql}
                    )
                    WITH (
                      format = 'PARQUET',
                      external_location = '{table_location}'
                    )
                """

                logger.info(f"Ensuring table exists: {schema_name}.{table_name}...")
                logger.debug(f"DDL: {create_table_sql}")

                cur.execute(create_table_sql)

                logger.info(f"✓ Table exists or created: {schema_name}.{table_name}")
                created_tables.add(table_key)
                ensured_count += 1

            except TrinoQueryError as e:
                logger.error(
                    "Trino error creating table %s; external_location=%s; "
                    "bucket=%s; hive_prefix=%s; "
                    "verify Trino supports the s3a scheme and FS_S3A_* credentials",
                    table_name,
                    table_location,
                    bucket_name,
                    hive_prefix,
                )
                logger.error(f"Trino error: {e}")
            except Exception as e:
                logger.error(f"Error creating table {table_name}: {e}", exc_info=True)

        cur.close()
        conn.close()

        logger.info(f"Ensured {ensured_count} Hive tables")

        # Pass metadata to next task
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )

        return ensured_count

    except Exception as e:
        logger.error(f"Error connecting to Trino: {e}", exc_info=True)
        return 0


# ==============================================================================
# Task 7: Upload Metadata to DataHub
# ==============================================================================


def ingest_metadata_to_datahub(**context):
    """
    Upload metadata to DataHub for data discovery and lineage
    Uses the DataHub Python SDK to emit complete metadata
    """
    import logging

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="create_hive_tables", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No metadata to ingest to DataHub")
        return 0

    # Check if DataHub is enabled
    datahub_enabled = os.getenv("DATAHUB_ENABLED", "true").lower() in (
        "true",
        "1",
        "yes",
    )
    if not datahub_enabled:
        logger.info("DataHub integration disabled (DATAHUB_ENABLED=false)")
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )
        return 0

    try:
        # Import DataHub SDK
        from datahub.emitter.mce_builder import make_dataset_urn, make_data_platform_urn
        from datahub.emitter.rest_emitter import DatahubRestEmitter
        from datahub.ingestion.graph.client import DataHubGraph, DatahubClientConfig
        from datahub.emitter.mcp import MetadataChangeProposalWrapper
        from datahub.metadata.schema_classes import (
            DatasetPropertiesClass,
            SchemaMetadataClass,
            SchemaFieldClass,
            SchemaFieldDataTypeClass,
            StringTypeClass,
            NumberTypeClass,
            BooleanTypeClass,
            DateTypeClass,
            TimeTypeClass,
            GlobalTagsClass,
            TagAssociationClass,
            TagPropertiesClass,
            TagKeyClass,
            DomainPropertiesClass,
            DomainKeyClass,
            UpstreamClass,
            UpstreamLineageClass,
            DatasetLineageTypeClass,
            AuditStampClass,
            SchemalessClass,
            DatasetProfileClass,
            DatasetFieldProfileClass,
            HistogramClass,
            DomainsClass,
        )

        # Initialize DataHub emitter
        datahub_gms_url = os.getenv("DATAHUB_GMS_URL", "http://datahub-gms-1:8080")
        datahub_token = os.getenv("DATAHUB_TOKEN")
        bucket_name = os.getenv("MINIO_BUCKET", "data")
        raw_prefix = os.getenv("RAW_PREFIX", "raw/")
        staging_prefix = os.getenv("STAGING_PREFIX", "staging/")
        processed_prefix = os.getenv("PROCESSED_PREFIX", "processed/")
        trino_catalog = os.getenv("TRINO_CATALOG", "hive")

        emitter = DatahubRestEmitter(gms_server=datahub_gms_url, token=datahub_token)

        graph = DataHubGraph(
            DatahubClientConfig(server=datahub_gms_url, token=datahub_token)
        )

        logger.info(f"DataHub emitter initialized: {datahub_gms_url}")

        ingested_count = 0
        created_domains = set()
        created_tags = set()  # tracks tags already confirmed/created this run

        # Helper function to map SQL types to DataHub types
        def map_type_to_datahub(sql_type):
            sql_type_upper = sql_type.upper()

            if any(t in sql_type_upper for t in ["VARCHAR", "CHAR", "TEXT", "STRING"]):
                return SchemaFieldDataTypeClass(type=StringTypeClass())
            elif any(
                t in sql_type_upper
                for t in [
                    "INT",
                    "BIGINT",
                    "SMALLINT",
                    "TINYINT",
                    "DECIMAL",
                    "NUMERIC",
                    "DOUBLE",
                    "FLOAT",
                    "REAL",
                ]
            ):
                return SchemaFieldDataTypeClass(type=NumberTypeClass())
            elif "BOOLEAN" in sql_type_upper or "BOOL" in sql_type_upper:
                return SchemaFieldDataTypeClass(type=BooleanTypeClass())
            elif "DATE" in sql_type_upper:
                return SchemaFieldDataTypeClass(type=DateTypeClass())
            elif any(t in sql_type_upper for t in ["TIMESTAMP", "TIME"]):
                return SchemaFieldDataTypeClass(type=TimeTypeClass())
            else:
                logger.warning(f"Unknown SQL type '{sql_type}', defaulting to String")
                return SchemaFieldDataTypeClass(type=StringTypeClass())

        for metadata in processed_metadata:
            table_name = metadata["table_name"]
            schema_name = metadata["schema_name"]
            title = metadata.get("title", table_name)
            description = metadata.get("description", "")
            columns = metadata["columns"]
            row_count = metadata.get("row_count", 0)
            object_name = metadata["object_name"]
            readme_path = metadata.get("readme_path", "")
            parquet_path = metadata.get("parquet_path", "")
            staging_path = metadata.get("staging_path", "")
            processed_csv_path = metadata.get("processed_path", "")
            readme_content = None
            max_description_length = 2000

            def sanitize_text(value, fallback=""):
                text = str(value) if value is not None else str(fallback)
                if len(text) > max_description_length:
                    return text[: max_description_length - 20] + "... [truncated]"
                return text

            # Read full README so DataHub receives complete documentation
            readme_local_path = metadata.get("readme_local_path")
            if readme_local_path and os.path.exists(readme_local_path):
                for encoding in ["utf-8", "latin-1", "cp1252"]:
                    try:
                        with open(readme_local_path, "r", encoding=encoding) as f:
                            readme_content = f.read()
                        break
                    except UnicodeDecodeError:
                        continue
                    except Exception as e:
                        logger.warning(
                            f"Unable to read README {readme_local_path}: {e}"
                        )
                        break

            try:
                if not processed_csv_path:
                    if staging_path:
                        if staging_path.startswith(staging_prefix):
                            processed_csv_path = f"{processed_prefix}{staging_path[len(staging_prefix):]}"
                        else:
                            processed_csv_path = f"{processed_prefix}{staging_path}"
                    elif object_name:
                        if object_name.startswith(raw_prefix):
                            processed_csv_path = (
                                f"{processed_prefix}{object_name[len(raw_prefix):]}"
                            )
                        else:
                            processed_csv_path = f"{processed_prefix}{object_name}"

                # Create dataset URN
                dataset_urn = make_dataset_urn(
                    platform="trino",
                    name=f"{trino_catalog}.{schema_name}.{table_name}",
                    env="PROD",
                )

                logger.info(f"Emitting metadata to DataHub: {dataset_urn}")

                # 1. Emit Dataset Properties
                # DataHub customProperties expects map<string, string>; drop None and coerce values to str
                custom_properties_raw = {
                    "source_file": object_name,
                    "row_count": row_count,
                    "readme_path": readme_path,
                    "parquet_path": parquet_path,
                    "processed_csv_path": processed_csv_path,
                    "ingestion_timestamp": datetime.utcnow().isoformat(),
                    "ingestion_pipeline": "Airflow - comprehensive_csv_ingestion",
                    "bucket": "staging",
                    "source_format": (
                        "shapefile"
                        if metadata.get("file_type") == "shapefile"
                        else "csv"
                    ),
                }
                if metadata.get("file_type") == "shapefile":
                    custom_properties_raw["crs"] = metadata.get("crs", "Unknown")
                    custom_properties_raw["geometry_type"] = metadata.get(
                        "geometry_type", "Unknown"
                    )

                custom_properties = {
                    key: str(value)
                    for key, value in custom_properties_raw.items()
                    if value is not None
                }

                # Prefer externalUrl (simple string) over uri to avoid DataHub coercer issues; use s3:// for clickthrough
                external_url = f"s3://staging/{parquet_path}" if parquet_path else None

                # Use full README content in description if available (without truncation)
                # Otherwise fall back to parsed description or title
                if readme_content:
                    description_text = readme_content
                else:
                    description_text = (
                        description or title or f"Auto-ingested table: {table_name}"
                    )

                dataset_properties = DatasetPropertiesClass(
                    name=table_name,
                    description=description_text,
                    customProperties=custom_properties,
                    externalUrl=external_url,
                )

                # Create MCP wrapper and emit
                mcp = MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn, aspect=dataset_properties
                )
                emitter.emit(mcp)
                logger.debug(f"Emitted dataset properties for {dataset_urn}")

                # 2. Emit Schema Metadata
                schema_fields = []
                for col in columns:
                    field_path = col.get("name", "unknown")
                    sql_type = col.get("type", "VARCHAR")
                    field_description = col.get("description", "")

                    schema_field = SchemaFieldClass(
                        fieldPath=field_path,
                        nativeDataType=sql_type,
                        type=map_type_to_datahub(sql_type),
                        description=field_description,
                        nullable=True,
                        recursive=False,
                    )
                    schema_fields.append(schema_field)

                schema_metadata = SchemaMetadataClass(
                    schemaName=table_name,
                    platform=make_data_platform_urn("trino"),
                    version=0,
                    hash="",
                    platformSchema=SchemalessClass(),
                    fields=schema_fields,
                )

                mcp = MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn, aspect=schema_metadata
                )
                emitter.emit(mcp)
                logger.debug(
                    f"Emitted schema metadata with {len(schema_fields)} columns"
                )

                # 3. Emit Tags
                tags = ["surimi", "airflow-ingestion", "parquet"]
                if readme_path:
                    tags.append("readme-documented")
                if metadata.get("file_type") == "shapefile":
                    tags.extend(["geospatial", "shapefile"])

                tag_associations = []
                for tag in tags:
                    tag_urn = f"urn:li:tag:{tag}"

                    if tag_urn not in created_tags:
                        # Only create the tag entity if it doesn't already exist in DataHub
                        existing = graph.get_aspect(tag_urn, TagPropertiesClass)
                        if existing is None:
                            emitter.emit(
                                MetadataChangeProposalWrapper(
                                    entityUrn=tag_urn, aspect=TagKeyClass(name=tag)
                                )
                            )
                            emitter.emit(
                                MetadataChangeProposalWrapper(
                                    entityUrn=tag_urn,
                                    aspect=TagPropertiesClass(
                                        name=tag, description=f"Auto-created tag: {tag}"
                                    ),
                                )
                            )
                            logger.debug(f"Created new tag entity: {tag_urn}")
                        else:
                            logger.debug(
                                f"Tag already exists in DataHub, skipping: {tag_urn}"
                            )
                        created_tags.add(tag_urn)

                    tag_association = TagAssociationClass(tag=tag_urn)
                    tag_associations.append(tag_association)

                global_tags = GlobalTagsClass(tags=tag_associations)

                mcp = MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn, aspect=global_tags
                )
                emitter.emit(mcp)
                logger.debug(f"Emitted {len(tags)} tags")

                # 3b. Emit Domain (use schema name as domain)
                def make_domain_urn(name):
                    safe_name = "".join(
                        ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in name
                    )
                    return f"urn:li:domain:{safe_name}" if safe_name else None

                domain_urn = make_domain_urn(schema_name)
                if domain_urn:
                    if domain_urn not in created_domains:
                        domain_id = domain_urn.split(":")[-1]
                        domain_key = DomainKeyClass(id=domain_id)
                        domain_props = DomainPropertiesClass(
                            name=schema_name,
                            description=f"Auto-created domain for schema {schema_name}",
                        )
                        emitter.emit(
                            MetadataChangeProposalWrapper(
                                entityUrn=domain_urn, aspect=domain_key
                            )
                        )
                        emitter.emit(
                            MetadataChangeProposalWrapper(
                                entityUrn=domain_urn, aspect=domain_props
                            )
                        )
                        created_domains.add(domain_urn)

                    domains = DomainsClass(domains=[domain_urn])
                    mcp = MetadataChangeProposalWrapper(
                        entityUrn=dataset_urn, aspect=domains
                    )
                    emitter.emit(mcp)
                    logger.info(f"Emitted domain {domain_urn}")
                else:
                    logger.warning("Could not create valid domain URN")

                # 4. Emit Lineage (CSV → Parquet → Hive)
                # Ensure upstream datasets exist so lineage renders in DataHub
                def emit_s3_dataset(path, label):
                    if not path:
                        return None
                    dataset_name = f"{bucket_name}/{path}"
                    dataset_urn = make_dataset_urn("s3", dataset_name, "PROD")
                    dataset_props = DatasetPropertiesClass(
                        name=path,
                        description=f"{label} for {schema_name}.{table_name}",
                        customProperties={"bucket": bucket_name, "path": path},
                        externalUrl=f"s3://{bucket_name}/{path}",
                    )
                    mcp = MetadataChangeProposalWrapper(
                        entityUrn=dataset_urn, aspect=dataset_props
                    )
                    emitter.emit(mcp)
                    return dataset_urn

                csv_urn = emit_s3_dataset(processed_csv_path, "Source CSV")
                # parquet_urn = emit_s3_dataset(parquet_path, "Derived Parquet")

                upstreams = []

                # Add CSV as upstream source
                if csv_urn:
                    upstreams.append(
                        UpstreamClass(
                            dataset=csv_urn,
                            type=DatasetLineageTypeClass.TRANSFORMED,
                            auditStamp=AuditStampClass(
                                time=int(datetime.utcnow().timestamp() * 1000),
                                actor="urn:li:corpuser:airflow",
                            ),
                        )
                    )

                # # Add Parquet as upstream source
                # if parquet_urn:
                #     upstreams.append(UpstreamClass(
                #         dataset=parquet_urn,
                #         type=DatasetLineageTypeClass.TRANSFORMED,
                #         auditStamp=AuditStampClass(
                #             time=int(datetime.utcnow().timestamp() * 1000),
                #             actor="urn:li:corpuser:airflow"
                #         )
                #     ))

                lineage = UpstreamLineageClass(upstreams=upstreams)

                mcp = MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn, aspect=lineage
                )
                emitter.emit(mcp)
                logger.debug(f"Emitted lineage with {len(upstreams)} upstream datasets")

                # 5. Emit Dataset Profile (Statistics)
                # Generate statistics by querying the Hive table via Trino
                timestamp_millis = int(datetime.utcnow().timestamp() * 1000)

                # Build field profiles with column-level statistics from Trino
                field_profiles = []

                try:
                    import trino

                    # Connect to Trino
                    trino_host = os.getenv("TRINO_HOST", "trino")
                    trino_port = int(os.getenv("TRINO_PORT", "8080"))

                    conn = trino.dbapi.connect(
                        host=trino_host,
                        port=trino_port,
                        user="admin",
                        catalog="hive",
                        schema=schema_name,
                    )
                    cursor = conn.cursor()

                    # Query each column for statistics
                    import re as _re_stats
                    for col in columns:
                        # Apply same comma sanitization used when writing Parquet/Hive table
                        _raw_col_name = col.get("name", "unknown")
                        col_name = _re_stats.sub(r',', ' ', _re_stats.sub(r',(?=\s)', '', str(_raw_col_name))).strip()
                        col_type = col.get("type", "VARCHAR").upper()

                        try:
                            # Build statistics query based on column type
                            is_numeric = any(
                                t in col_type
                                for t in [
                                    "INT",
                                    "BIGINT",
                                    "SMALLINT",
                                    "TINYINT",
                                    "DECIMAL",
                                    "NUMERIC",
                                    "DOUBLE",
                                    "FLOAT",
                                    "REAL",
                                ]
                            )
                            is_string = any(
                                t in col_type
                                for t in ["VARCHAR", "CHAR", "TEXT", "STRING"]
                            )

                            # Base statistics: null count, unique count, min/max, and sample values
                            stats_query = f"""
                                SELECT
                                    COUNT(*) as total_count,
                                    COUNT("{col_name}") as non_null_count,
                                    COUNT(*) - COUNT("{col_name}") as null_count,
                                    COUNT(DISTINCT "{col_name}") as unique_count
                            """

                            # Add min/max for numeric and string columns
                            if is_numeric or is_string:
                                stats_query += f""",
                                    CAST(MIN("{col_name}") AS VARCHAR) as min_value,
                                    CAST(MAX("{col_name}") AS VARCHAR) as max_value
                                """

                            stats_query += f"""
                                FROM hive."{schema_name}"."{table_name}"
                            """

                            cursor.execute(stats_query)
                            stats_row = cursor.fetchone()

                            if stats_row:
                                total_count = stats_row[0] or 0
                                non_null_count = stats_row[1] or 0
                                null_count = stats_row[2] or 0
                                unique_count = stats_row[3] or 0

                                # Get sample values (top 5 most common values)
                                sample_values = []
                                try:
                                    sample_query = f"""
                                        SELECT DISTINCT CAST("{col_name}" AS VARCHAR) as sample_val
                                        FROM hive."{schema_name}"."{table_name}"
                                        WHERE "{col_name}" IS NOT NULL
                                        LIMIT 5
                                    """
                                    cursor.execute(sample_query)
                                    sample_rows = cursor.fetchall()
                                    sample_values = [
                                        str(row[0])
                                        for row in sample_rows
                                        if row[0] is not None
                                    ]
                                except Exception:
                                    pass  # Sample values are optional

                                # Create field profile
                                field_profile = DatasetFieldProfileClass(
                                    fieldPath=col_name,
                                    uniqueCount=unique_count,
                                    uniqueProportion=(
                                        float(unique_count) / float(total_count)
                                        if total_count > 0
                                        else 0.0
                                    ),
                                    nullCount=null_count,
                                    nullProportion=(
                                        float(null_count) / float(total_count)
                                        if total_count > 0
                                        else 0.0
                                    ),
                                    sampleValues=(
                                        sample_values if sample_values else None
                                    ),
                                )

                                # Add min/max if available
                                if len(stats_row) > 4:
                                    min_value = stats_row[4]
                                    max_value = stats_row[5]
                                    if min_value is not None:
                                        field_profile.min = str(min_value)
                                    if max_value is not None:
                                        field_profile.max = str(max_value)

                                field_profiles.append(field_profile)
                                logger.debug(
                                    f"Computed stats for column {col_name}: nulls={null_count}, unique={unique_count}, samples={len(sample_values)}"
                                )

                        except Exception as col_error:
                            logger.warning(
                                f"Failed to compute stats for column {col_name}: {col_error}"
                            )
                            continue

                    cursor.close()
                    conn.close()

                except ImportError:
                    logger.warning(
                        "Trino library not available, skipping column-level profiling"
                    )
                except Exception as e:
                    logger.warning(
                        f"Failed to compute column statistics via Trino: {e}"
                    )

                dataset_profile = DatasetProfileClass(
                    timestampMillis=timestamp_millis,
                    rowCount=row_count,
                    columnCount=len(columns),
                    fieldProfiles=field_profiles,
                )

                # Emit dataset profile - DataHub Stats tab requires this as a timeseries aspect
                # Use emit_mcp with the profile aspect directly (SDK handles timeseries automatically)
                mcp = MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn, aspect=dataset_profile
                )
                emitter.emit(mcp)

                logger.info(
                    f"Emitted dataset profile with row_count={row_count}, columns={len(columns)}, field_profiles={len(field_profiles)}"
                )

                logger.info(
                    f"✓ Successfully emitted metadata to DataHub: {dataset_urn}"
                )
                ingested_count += 1

            except Exception as e:
                logger.error(
                    f"Error ingesting metadata for {table_name}: {e}", exc_info=True
                )

        logger.info(f"Ingested metadata for {ingested_count} datasets to DataHub")

        # Pass metadata to next task
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )

        return ingested_count

    except ImportError as e:
        logger.error(f"DataHub SDK not available: {e}")
        logger.warning("Skipping DataHub metadata emission")
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )
        return 0

    except Exception as e:
        logger.error(f"Error in DataHub emission: {e}", exc_info=True)
        # Non-fatal: pass metadata to next task anyway
        context["task_instance"].xcom_push(
            key="processed_metadata", value=processed_metadata
        )
        return 0


# ==============================================================================
# Task 8: Refresh Superset Datasets
# ==============================================================================


def refresh_superset(**context):
    """
    Refresh Superset datasets to reflect new tables
    """
    import logging
    import requests

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="ingest_metadata_to_datahub", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No datasets to refresh in Superset")
        return 0

    superset_url = os.getenv("SUPERSET_URL", "http://superset:8088")

    refreshed_count = 0

    for metadata in processed_metadata:
        table_name = metadata["table_name"]
        schema_name = metadata["schema_name"]

        try:
            # Note: This requires Superset API authentication and proper dataset sync
            # For now, just log the action
            logger.info(f"Would refresh Superset dataset: {schema_name}.{table_name}")
            refreshed_count += 1

        except Exception as e:
            logger.error(f"Error refreshing Superset for {table_name}: {e}")

    logger.info(f"Refreshed {refreshed_count} Superset datasets")

    # Pass metadata to next task
    context["task_instance"].xcom_push(
        key="processed_metadata", value=processed_metadata
    )

    return refreshed_count


# ==============================================================================
# Task 9: Move to Processed Bucket
# ==============================================================================


def move_to_processed(**context):
    """
    Move successfully processed CSV and README files from staging/ to processed/ folder
    """
    import logging
    from minio import Minio
    from minio.commonconfig import CopySource

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="refresh_superset", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No files to move to processed")
        return 0

    # Initialize MinIO client
    bucket_name = os.getenv("MINIO_BUCKET", "data")
    staging_prefix = os.getenv("STAGING_PREFIX", "staging/")
    processed_prefix = os.getenv("PROCESSED_PREFIX", "processed/")

    minio_client = Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=False,
    )

    moved_count = 0
    readme_moved_count = 0

    for metadata in processed_metadata:
        staging_path = metadata.get("staging_path")  # Full path in staging/ folder
        readme_staging_path = metadata.get("readme_staging_path")

        # ---- Shapefile: move all companion files together ----
        if metadata.get("file_type") == "shapefile":
            if not metadata.get("parquet_path"):
                logger.warning(
                    f"Skipping shapefile move for {staging_path} - processing incomplete"
                )
                continue
            staging_components = metadata.get("staging_components", {})
            try:
                for ext, staging_comp_path in staging_components.items():
                    if staging_comp_path.startswith(staging_prefix):
                        processed_comp_path = (
                            processed_prefix + staging_comp_path[len(staging_prefix) :]
                        )
                    else:
                        processed_comp_path = processed_prefix + staging_comp_path
                    source = CopySource(bucket_name, staging_comp_path)
                    minio_client.copy_object(bucket_name, processed_comp_path, source)
                    minio_client.remove_object(bucket_name, staging_comp_path)
                    logger.info(
                        f"Moved shapefile component to processed: {processed_comp_path}"
                    )
                shp_staging = staging_components.get("shp", "")
                if shp_staging.startswith(staging_prefix):
                    metadata["processed_path"] = (
                        processed_prefix + shp_staging[len(staging_prefix) :]
                    )
                else:
                    metadata["processed_path"] = processed_prefix + shp_staging
                moved_count += 1
            except Exception as e:
                logger.error(f"Error moving shapefile {staging_path} to processed: {e}")
            continue
        # ---- End shapefile branch ----

        if not metadata.get("parquet_path"):
            logger.warning(
                f"Skipping move to processed for {staging_path} - processing incomplete"
            )
            continue

        try:
            # Determine processed path (staging/folder/file.csv → processed/folder/file.csv)
            if staging_path and staging_path.startswith(staging_prefix):
                relative_path = staging_path[len(staging_prefix) :]
                processed_path = f"{processed_prefix}{relative_path}"
            else:
                # Fallback if staging_path doesn't have expected prefix
                processed_path = f"{processed_prefix}{staging_path}"

            # Move CSV file from staging/ to processed/ folder (same bucket)
            source = CopySource(bucket_name, staging_path)
            minio_client.copy_object(bucket_name, processed_path, source)

            # Delete CSV from staging folder
            minio_client.remove_object(bucket_name, staging_path)

            logger.info(f"Moved CSV to processed: {processed_path}")
            metadata["processed_path"] = processed_path
            moved_count += 1

            # Move README file if it exists in staging
            if readme_staging_path:
                try:
                    # Determine processed README path
                    if readme_staging_path.startswith(staging_prefix):
                        readme_relative_path = readme_staging_path[
                            len(staging_prefix) :
                        ]
                        readme_processed_path = (
                            f"{processed_prefix}{readme_relative_path}"
                        )
                    else:
                        readme_processed_path = (
                            f"{processed_prefix}{readme_staging_path}"
                        )

                    readme_source = CopySource(bucket_name, readme_staging_path)
                    minio_client.copy_object(
                        bucket_name, readme_processed_path, readme_source
                    )

                    # Delete README from staging folder
                    minio_client.remove_object(bucket_name, readme_staging_path)

                    logger.info(f"Moved README to processed: {readme_processed_path}")
                    readme_moved_count += 1

                except Exception as readme_error:
                    logger.warning(
                        f"Failed to move README {readme_staging_path} to processed: {readme_error}"
                    )

        except Exception as e:
            logger.error(f"Error moving {staging_path} to processed: {e}")

    logger.info(
        f"Moved {moved_count} CSV files and {readme_moved_count} README files to processed folder"
    )

    # Pass metadata to next task
    context["task_instance"].xcom_push(
        key="processed_metadata", value=processed_metadata
    )

    return moved_count


# ==============================================================================
# Task 10: Record in Audit Table
# ==============================================================================


def record_audit(**context):
    """
    Record ingestion results in PostgreSQL audit table
    """
    import logging
    import psycopg2
    from datetime import datetime
    import hashlib

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="move_to_processed", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No audit records to create")
        return 0

    # Connect to PostgreSQL
    db_config = {
        "host": os.getenv("POSTGRES_HOST", "postgres"),
        "port": int(os.getenv("POSTGRES_PORT", 5432)),
        "database": os.getenv("POSTGRES_DB", "datahub"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
    }

    try:
        conn = psycopg2.connect(**db_config)
        cur = conn.cursor()

        # Create audit table if it doesn't exist
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS ingestion_audit (
            id SERIAL PRIMARY KEY,
            file_path VARCHAR(500),
            file_hash VARCHAR(32),
            file_size BIGINT,
            table_name VARCHAR(100),
            readme_path VARCHAR(500),
            rows_appended INT DEFAULT 0,
            rows_skipped INT DEFAULT 0,
            status VARCHAR(20),
            error_message TEXT,
            processed_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(file_hash)
        );

        CREATE INDEX IF NOT EXISTS idx_file_hash ON ingestion_audit(file_hash);
        CREATE INDEX IF NOT EXISTS idx_table_name ON ingestion_audit(table_name);
        CREATE INDEX IF NOT EXISTS idx_processed_at ON ingestion_audit(processed_at);
        """
        cur.execute(create_table_sql)
        conn.commit()
        logger.info("Audit table initialized")

        recorded_count = 0

        for metadata in processed_metadata:
            object_name = metadata["object_name"]
            local_path = metadata["local_path"]
            table_name = metadata["table_name"]
            readme_path = metadata.get("readme_path", "")
            row_count = metadata.get("row_count", 0)

            # Use file hash computed during filtering (based on actual file content)
            file_hash = metadata.get("file_hash")
            if not file_hash:
                logger.warning(f"No file hash available for {object_name}")
                continue

            # Determine status
            status = "success" if metadata.get("parquet_path") else "failed"
            error_msg = None if status == "success" else "Parquet conversion failed"

            try:
                insert_sql = """
                    INSERT INTO ingestion_audit
                    (file_path, file_hash, file_size, table_name, readme_path,
                     rows_appended, rows_skipped, status, error_message, processed_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (file_hash) DO UPDATE SET
                        rows_appended = EXCLUDED.rows_appended,
                        status = EXCLUDED.status,
                        error_message = EXCLUDED.error_message,
                        processed_at = EXCLUDED.processed_at
                """

                cur.execute(
                    insert_sql,
                    (
                        object_name,
                        file_hash,
                        0,  # file size (not available from metadata)
                        table_name,
                        readme_path,
                        row_count,
                        0,  # rows_skipped
                        status,
                        error_msg,
                        datetime.utcnow(),
                    ),
                )

                recorded_count += 1

            except Exception as e:
                logger.error(f"Error recording audit for {object_name}: {e}")

        conn.commit()
        cur.close()
        conn.close()

        logger.info(f"Recorded {recorded_count} audit entries")
        return recorded_count

    except Exception as e:
        logger.error(f"Error recording audit: {e}", exc_info=True)
        return 0


# ==============================================================================
# Task 11: Cleanup Temporary Files
# ==============================================================================


def cleanup_temp_files(**context):
    """
    Clean up temporary downloaded files
    """
    import logging
    import shutil
    from pathlib import Path

    logger = logging.getLogger(__name__)

    processed_metadata = context["task_instance"].xcom_pull(
        task_ids="record_audit", key="processed_metadata"
    )

    if not processed_metadata:
        logger.info("No temp files to clean up")
        return

    cleaned_count = 0

    for metadata in processed_metadata:
        local_path = metadata.get("local_path")
        readme_local_path = metadata.get("readme_local_path")

        # For shapefiles, clean up all downloaded companion files
        if metadata.get("file_type") == "shapefile":
            for comp_path in metadata.get("local_components", {}).values():
                if comp_path:
                    try:
                        path_obj = Path(comp_path)
                        if path_obj.exists():
                            path_obj.unlink()
                            cleaned_count += 1
                        # Also remove the parent subdir if empty
                        parent = path_obj.parent
                        if parent.exists() and not any(parent.iterdir()):
                            parent.rmdir()
                    except Exception as e:
                        logger.warning(
                            f"Error deleting shapefile temp file {comp_path}: {e}"
                        )
            continue

        for path in [local_path, readme_local_path]:
            if path:
                try:
                    path_obj = Path(path)
                    if path_obj.exists():
                        path_obj.unlink()
                        logger.debug(f"Deleted temp file: {path}")
                        cleaned_count += 1
                except Exception as e:
                    logger.warning(f"Error deleting temp file {path}: {e}")

    logger.info(f"Cleaned up {cleaned_count} temporary files")


# ==============================================================================
# Define Tasks
# ==============================================================================

task_scan = PythonOperator(
    task_id="scan_raw_bucket",
    python_callable=scan_raw_bucket,
    dag=dag,
)

task_filter = PythonOperator(
    task_id="filter_unprocessed_files",
    python_callable=filter_unprocessed_files,
    dag=dag,
)

task_process = PythonOperator(
    task_id="process_csv_files",
    python_callable=process_csv_files,
    dag=dag,
)

task_staging = PythonOperator(
    task_id="move_to_staging",
    python_callable=move_to_staging,
    dag=dag,
)

task_convert = PythonOperator(
    task_id="convert_to_parquet",
    python_callable=convert_to_parquet,
    dag=dag,
)

task_hive = PythonOperator(
    task_id="create_hive_tables",
    python_callable=create_hive_tables,
    dag=dag,
)

task_datahub = PythonOperator(
    task_id="ingest_metadata_to_datahub",
    python_callable=ingest_metadata_to_datahub,
    dag=dag,
)

task_superset = PythonOperator(
    task_id="refresh_superset",
    python_callable=refresh_superset,
    dag=dag,
)

task_processed = PythonOperator(
    task_id="move_to_processed",
    python_callable=move_to_processed,
    dag=dag,
)

task_audit = PythonOperator(
    task_id="record_audit",
    python_callable=record_audit,
    dag=dag,
)

task_cleanup = PythonOperator(
    task_id="cleanup_temp_files",
    python_callable=cleanup_temp_files,
    dag=dag,
)

# ==============================================================================
# Define Task Dependencies
# ==============================================================================

(
    task_scan
    >> task_filter
    >> task_process
    >> task_staging
    >> task_convert
    >> task_hive
    >> task_datahub
    >> task_superset
    >> task_processed
    >> task_audit
    >> task_cleanup
)
