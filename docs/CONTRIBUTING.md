# Contributing to SURIMI DataLab

Thank you for your interest in contributing to SURIMI DataLab! This guide will help you get started with development.

## Table of Contents

- [Development Setup](#development-setup)
- [Project Structure](#project-structure)
- [Development Workflow](#development-workflow)
- [Testing](#testing)
- [Code Style](#code-style)
- [Common Development Tasks](#common-development-tasks)
- [Debugging](#debugging)

## Development Setup

### Prerequisites

- Docker & Docker Compose (v20.10+)
- Python 3.11+ (for local development)
- Git
- Your favorite IDE (VS Code, PyCharm, etc.)

### Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd surimi-datalab

# Build custom Superset image (includes Trino driver)
docker-compose build superset

# Start all services
docker-compose up -d

# Initialize Superset
docker exec superset superset db upgrade
docker exec superset superset init
docker exec superset superset fab create-admin \
  --username admin \
  --firstname Admin \
  --lastname User \
  --email admin@superset.com \
  --password admin

# Create MinIO buckets
docker exec -it minio bash -c "mkdir -p /bucket_data/data/raw /bucket_data/data/staging /bucket_data/data/processed"
```

### Local Python Development

For developing ingestion scripts locally:

```bash
cd ingestion
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

pip install -r requirements.txt

# Set environment variables
export POSTGRES_HOST=localhost
export POSTGRES_PORT=5432
export POSTGRES_DB=datahub
export POSTGRES_USER=postgres
export POSTGRES_PASSWORD=postgres
export MINIO_ENDPOINT=localhost:9000
export MINIO_ACCESS_KEY=minioadmin
export MINIO_SECRET_KEY=minioadmin
```

## Project Structure

```
surimi-datalab/
├── airflow/                      # Airflow configuration
│   ├── dags/                    # DAG definitions
│   ├── logs/                    # Airflow logs
│   └── plugins/                 # Custom Airflow plugins
│
├── ingestion/                    # CSV ingestion service
│   ├── Dockerfile               # Container image definition
│   ├── requirements.txt         # Python dependencies
│   └── scripts/
│       ├── enhanced_monitor.py  # Main orchestration daemon
│       ├── readme_parser.py     # README metadata parser
│       ├── file_tracker.py      # File deduplication tracker
│       ├── csv_matcher.py       # CSV validation
│       ├── csv_schema_detector.py # Auto schema detection
│       └── trino_integration.py # Trino/Hive integration
│
├── trino/                        # Trino configuration
│   └── etc/
│       ├── config.properties    # Trino server config
│       ├── jvm.config          # JVM settings
│       ├── node.properties     # Node identification
│       ├── core-site.xml       # Hadoop S3 config
│       └── catalog/
│           └── hive.properties # Hive connector config
│
├── postgres/                     # PostgreSQL initialization
│   └── postgres-init.sql        # Database setup script
│
├── docker-compose.yml           # Service orchestration
├── README.md                    # Project overview
├── QUICKSTART.md               # Setup guide
├── ARCHITECTURE_GUIDE.md       # Technical documentation
├── DEPLOYMENT_CHECKLIST.md     # Production deployment
└── CLAUDE.md                   # AI assistant guide
```

## Development Workflow

### Making Changes to Ingestion Service

1. **Edit Python code** in `airflow/dags/ingestion_scripts/`
2. **Test locally** (if possible)
3. **Rebuild container:**
   ```bash
   docker-compose build airflow-scheduler
   ```
4. **Restart service:**
   ```bash
   docker-compose up -d airflow-scheduler
   ```
5. **Check logs:**
   ```bash
   docker-compose logs -f airflow-scheduler
   ```

### Making Changes to Airflow DAGs

1. **Edit DAG files** in `airflow/dags/`
2. **No rebuild needed** - Airflow auto-detects changes
3. **Refresh Airflow UI** to see new DAGs
4. **Check for errors:**
   ```bash
   docker-compose logs airflow-webserver
   docker-compose logs airflow-scheduler
   ```

### Making Changes to Trino Configuration

1. **Edit config files** in `trino/etc/`
2. **Restart Trino:**
   ```bash
   docker-compose restart trino
   ```
3. **Verify connection:**
   ```bash
   docker exec -it trino trino --execute "SHOW CATALOGS"
   ```

### Making Changes to Superset

1. **Edit Dockerfile** in `superset/Dockerfile` (to add dependencies)
2. **Rebuild image:**
   ```bash
   docker-compose build superset
   ```
3. **Restart Superset:**
   ```bash
   docker-compose up -d superset
   ```
4. **Verify Trino driver:**
   ```bash
   docker exec superset ls /app/.venv/lib/python3.10/site-packages | grep trino
   ```

**Note:** Superset uses a custom Dockerfile to install the Trino/SQLAlchemy driver. The base image is `apache/superset:latest`, and we add:
- `trino` - Python Trino client
- `sqlalchemy-trino` - SQLAlchemy dialect for Trino

## Testing

### Unit Tests (Ingestion Service)

```bash
cd ingestion

# Run tests
pytest tests/

# Run with coverage
pytest --cov=scripts tests/

# Run specific test
pytest tests/test_readme_parser.py
```

### Integration Tests

```bash
# Test MinIO connection
docker exec airflow-scheduler python -c "
from minio import Minio
client = Minio('minio:9000', 'minioadmin', 'minioadmin', secure=False)
print(client.list_buckets())
"

# Test PostgreSQL connection
docker exec postgres psql -U postgres -d datahub -c "SELECT COUNT(*) FROM ingestion_audit;"

# Test Trino connection
docker exec trino trino --execute "SHOW CATALOGS"
```

### End-to-End Test

```bash
# 1. Upload test CSV
cat > test.csv << 'EOF'
id,name,value
1,test,100
EOF

docker cp test.csv minio:/data/raw/test_data/

# 2. Wait for ingestion (60 seconds max)
sleep 60

# 3. Check ingestion logs
docker-compose logs airflow-scheduler | grep "test.csv"

# 4. Verify in database
docker exec postgres psql -U postgres -d datahub -c \
  "SELECT * FROM ingestion_audit WHERE file_path LIKE '%test.csv%';"

# 5. Query via Trino (if table created)
docker exec trino trino --execute "SELECT * FROM hive.tables.test_data LIMIT 10"
```

## Code Style

### Python

Follow PEP 8 style guide:

```bash
# Install development tools
pip install black flake8 mypy

# Format code
black airflow/dags/ingestion_scripts/

# Check style
flake8 airflow/dags/ingestion_scripts/

# Type checking
mypy airflow/dags/ingestion_scripts/
```

### Code Conventions

- **Function names:** `snake_case`
- **Class names:** `PascalCase`
- **Constants:** `UPPER_SNAKE_CASE`
- **Private methods:** `_leading_underscore`
- **Docstrings:** Use Google style

Example:

```python
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)

class ReadmeParser:
    """Parse README files and extract schema metadata.

    Args:
        encoding: Default file encoding (default: 'utf-8')
    """

    def __init__(self, encoding: str = 'utf-8'):
        self.encoding = encoding

    def parse(self, file_path: str) -> Optional[ReadmeMetadata]:
        """Parse README file and return metadata.

        Args:
            file_path: Path to README file

        Returns:
            ReadmeMetadata object or None if parsing fails

        Raises:
            FileNotFoundError: If file doesn't exist
        """
        logger.info(f"Parsing README: {file_path}")
        # Implementation...
```

## Common Development Tasks

### Add New CSV Schema Parser

1. Edit `airflow/dags/ingestion_scripts/csv_schema_detector.py`
2. Add new type detection logic
3. Update tests
4. Rebuild and test

### Add New Trino Connector

1. Create new properties file in `trino/etc/catalog/`
2. Example for MySQL:
   ```properties
   connector.name=mysql
   connection-url=jdbc:mysql://mysql:3306
   connection-user=myuser
   connection-password=mypass
   ```
3. Restart Trino
4. Test: `SHOW CATALOGS`

### Add New Airflow DAG

1. Create Python file in `airflow/dags/`
2. Example template:
   ```python
   from airflow import DAG
   from airflow.operators.python import PythonOperator
   from datetime import datetime

   def my_task():
       print("Hello from Airflow!")

   with DAG(
       'my_new_dag',
       start_date=datetime(2025, 1, 1),
       schedule_interval='@daily',
       catchup=False
   ) as dag:

       task = PythonOperator(
           task_id='my_task',
           python_callable=my_task
       )
   ```
3. Check Airflow UI for errors

### Modify Ingestion Pipeline Logic

Example: Add data quality checks

1. Create new file `airflow/dags/ingestion_scripts/data_quality.py`:
   ```python
   import pandas as pd
   from typing import List, Dict

   class DataQualityChecker:
       def check_nulls(self, df: pd.DataFrame) -> Dict[str, float]:
           """Return percentage of nulls per column."""
           return (df.isnull().sum() / len(df) * 100).to_dict()

       def check_duplicates(self, df: pd.DataFrame) -> int:
           """Return number of duplicate rows."""
           return df.duplicated().sum()
   ```

2. Integrate in `enhanced_monitor.py`:
   ```python
   from data_quality import DataQualityChecker

   # In process_csv_file method:
   checker = DataQualityChecker()
   null_pct = checker.check_nulls(df)
   dup_count = checker.check_duplicates(df)

   logger.info(f"Null percentages: {null_pct}")
   logger.info(f"Duplicate rows: {dup_count}")
   ```

3. Rebuild and test

## Debugging

### Debug Ingestion Service

```bash
# Access container shell
docker exec -it airflow-scheduler bash

# Run Python interactively
python

>>> from readme_parser import ReadmeParser
>>> parser = ReadmeParser()
>>> meta = parser.parse('/data/raw/test/README.txt')
>>> print(meta.table_name)
>>> print(meta.columns)
```

### Debug with VS Code

1. Install Python extension
2. Create `.vscode/launch.json`:
   ```json
   {
     "version": "0.2.0",
     "configurations": [
       {
         "name": "Debug Ingestion",
         "type": "python",
         "request": "launch",
         "program": "${workspaceFolder}/airflow/dags/ingestion_scripts/enhanced_monitor.py",
         "console": "integratedTerminal",
         "env": {
           "POSTGRES_HOST": "localhost",
           "MINIO_ENDPOINT": "localhost:9000"
         }
       }
     ]
   }
   ```
3. Set breakpoints
4. Press F5 to debug

### Check Database State

```bash
# PostgreSQL ingestion audit
docker exec postgres psql -U postgres -d datahub -c "
  SELECT file_path, table_name, status, error_message, processed_at
  FROM ingestion_audit
  ORDER BY processed_at DESC
  LIMIT 20;
"

# Hive Metastore tables
docker exec trino trino --execute "SHOW TABLES FROM hive.tables"

# MinIO file list
docker exec minio ls -R /data/raw/
```

### Performance Profiling

```python
import cProfile
import pstats

# Profile a function
profiler = cProfile.Profile()
profiler.enable()

# Your code here
result = process_csv_file('/data/raw/large_file.csv')

profiler.disable()
stats = pstats.Stats(profiler)
stats.sort_stats('cumulative')
stats.print_stats(20)
```

### Memory Profiling

```python
from memory_profiler import profile

@profile
def process_large_csv(file_path):
    df = pd.read_csv(file_path)
    # Processing logic
    return df
```

## Git Workflow

### Branch Naming

- Features: `feature/description`
- Bug fixes: `fix/description`
- Documentation: `docs/description`
- Hotfix: `hotfix/description`

### Commit Messages

Follow conventional commits:

```
feat: add data quality checks to ingestion pipeline
fix: resolve encoding detection issue for Greek CSVs
docs: update QUICKSTART with Superset setup
refactor: simplify README parser regex patterns
test: add unit tests for csv_matcher
```

### Pull Request Process

1. Create feature branch
2. Make changes and commit
3. Write/update tests
4. Update documentation
5. Run tests locally
6. Push and create PR
7. Address review comments
8. Merge after approval

## Environment Variables Reference

## Resources

- [Trino Documentation](https://trino.io/docs/current/)
- [Apache Hive Documentation](https://hive.apache.org/)
- [MinIO Documentation](https://min.io/docs/)
- [Apache Superset Documentation](https://superset.apache.org/)
- [Apache Airflow Documentation](https://airflow.apache.org/docs/)
- [DataHub Documentation](https://datahubproject.io/docs/)

## Getting Help

- Check existing documentation in the repository
- Review `ARCHITECTURE_GUIDE.md` for technical details
- Check container logs: `docker-compose logs <service>`
- Use Claude Code AI assistant (see `CLAUDE.md`)

## License

See LICENSE file for details.

---

**Happy Coding!** 🚀

For questions or issues, please check the documentation or open an issue.
