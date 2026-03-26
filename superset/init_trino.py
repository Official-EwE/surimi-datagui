#!/usr/bin/env python3
"""
Initialize Superset with Trino database connection
This script runs after Superset is initialized to automatically add the Trino connection
"""
import time
import sys
import os

# Set up the environment to use Superset's application context
os.environ.setdefault('FLASK_APP', 'superset')

from superset import db
from superset.models.core import Database
from flask import Flask

TRINO_HOST = os.getenv("TRINO_HOST", "trino")
TRINO_PORT = os.getenv("TRINO_PORT", "8080")
TRINO_CATALOG = os.getenv("TRINO_CATALOG", "hive")
TRINO_SCHEMA = os.getenv("TRINO_SCHEMA", "default")
TRINO_USER = os.getenv("TRINO_USER", "admin")

TRINO_URI = f"trino://{TRINO_USER}@{TRINO_HOST}:{TRINO_PORT}/{TRINO_CATALOG}/{TRINO_SCHEMA}"

def wait_for_superset():
    """Wait for Superset to be fully initialized"""
    max_retries = 30
    retry_count = 0

    while retry_count < max_retries:
        try:
            # Try to query the database to see if it's ready
            Database.query.first()
            print("✓ Superset database is ready")
            return True
        except Exception as e:
            retry_count += 1
            print(f"Waiting for Superset to initialize... ({retry_count}/{max_retries})")
            print(f"  Error: {str(e)}")
            time.sleep(2)

    print("✗ Failed to connect to Superset database after max retries")
    return False

def add_trino_connection():
    """Add Trino database connection to Superset"""
    try:
        # Check if Trino connection already exists
        existing = Database.query.filter_by(database_name="Trino (Hive Catalog)").first()

        if existing:
            print("✓ Trino database connection already exists")
            return True

        # Create new Trino database connection
        trino_db = Database(
            database_name="Trino (Hive Catalog)",
            sqlalchemy_uri=TRINO_URI,
            expose_in_sqllab=True,
            allow_run_async=True,
            allow_dml=True,
            allow_file_upload=False,
            extra='{"allows_virtual_table_explore": true, "schemas_allowed_for_file_upload": []}'
        )

        db.session.add(trino_db)
        db.session.commit()

        print("✓ Successfully added Trino database connection")
        print(f"  - Database Name: {trino_db.database_name}")
        print(f"  - Connection URI: {TRINO_URI}")
        print(f"  - Database ID: {trino_db.id}")

        return True

    except Exception as e:
        print(f"✗ Error adding Trino connection: {str(e)}")
        db.session.rollback()
        return False

def main():
    """Main initialization function"""
    print("=" * 60)
    print("SURIMI DataLab - Superset Trino Initialization")
    print("=" * 60)

    try:
        # Import Superset app factory
        from superset.app import create_app

        # Create Flask app context
        app = create_app()

        with app.app_context():
            # Wait for Superset to be ready
            if not wait_for_superset():
                print("⚠ Warning: Could not verify Superset is ready, attempting to add connection anyway...")

            # Add Trino connection
            if not add_trino_connection():
                print("⚠ Warning: Failed to add Trino connection automatically")
                print("   You can add it manually via the Superset UI")
                sys.exit(1)

        print("=" * 60)
        print("✓ Initialization complete!")
        print("=" * 60)
        print("\nYou can now:")
        print("  1. Access Superset at http://localhost:8088")
        print("  2. Login with: admin / admin")
        print("  3. Go to Data > Databases to see the Trino connection")
        print("  4. Go to SQL Lab > SQL Editor to query Trino tables")
        print("\nExample query:")
        print("  SHOW TABLES FROM hive.default;")
        print("  SELECT * FROM hive.default.your_table LIMIT 10;")
        print()

    except Exception as e:
        print(f"✗ Error during initialization: {str(e)}")
        print("   You can add the Trino connection manually via the Superset UI")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
