-- PostgreSQL initialization script
-- This script is executed when the PostgreSQL container is first initialized
-- Made idempotent to allow safe re-runs

-- Create datahub database if it doesn't exist
SELECT 'CREATE DATABASE datahub'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'datahub')\gexec

-- Create superset database if it doesn't exist
SELECT 'CREATE DATABASE superset'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'superset')\gexec

-- Create hive_metastore database if it doesn't exist
SELECT 'CREATE DATABASE hive_metastore'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'hive_metastore')\gexec

-- Grant privileges (GRANT is idempotent in PostgreSQL)
GRANT ALL PRIVILEGES ON DATABASE datahub TO postgres;
GRANT ALL PRIVILEGES ON DATABASE superset TO postgres;
GRANT ALL PRIVILEGES ON DATABASE hive_metastore TO postgres;
