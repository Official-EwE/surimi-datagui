"""
CSV Schema Auto-Detector for SURIMI DataLab
Automatically detects schema from CSV files without requiring README
"""

import re
import pandas as pd
import chardet
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class ColumnDefinition:
    """Column metadata detected from CSV"""
    name: str
    type: str
    description: str = ""
    required: bool = False


@dataclass
class CsvMetadata:
    """Complete metadata auto-detected from CSV"""
    table_name: str
    title: str
    description: str
    columns: List[ColumnDefinition]
    schema_name: Optional[str] = None
    row_count: int = 0
    column_count: int = 0
    encoding: str = "utf-8"
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'table_name': self.table_name,
            'title': self.title,
            'description': self.description,
            'schema_name': self.schema_name,
            'columns': [
                {
                    'name': col.name,
                    'type': col.type,
                    'description': col.description,
                    'required': col.required
                }
                for col in self.columns
            ],
            'row_count': self.row_count,
            'column_count': self.column_count,
            'encoding': self.encoding,
        }


class CsvSchemaDetector:
    """Auto-detect schema from CSV files"""
    
    def __init__(self):
        """Initialize detector"""
        self.sample_size = 10000  # Sample first N rows for type detection

    def _detect_encoding(self, file_path: str) -> str:
        """
        Detect file encoding using chardet

        Args:
            file_path: Path to file

        Returns:
            Detected encoding (e.g., 'utf-8', 'iso-8859-1', 'windows-1252')
        """
        try:
            with open(file_path, 'rb') as f:
                # Read first 100KB for detection
                raw_data = f.read(100000)
                result = chardet.detect(raw_data)
                encoding = result['encoding']
                confidence = result['confidence']

                logger.info(f"Detected encoding: {encoding} (confidence: {confidence:.2%})")

                # Fallback to utf-8 if detection failed
                if not encoding or confidence < 0.5:
                    logger.warning(f"Low confidence encoding detection, falling back to utf-8")
                    return 'utf-8'

                # Treat ascii as utf-8 to allow high-bit chars without failing
                if encoding.lower() == 'ascii':
                    logger.info("Detected ascii; using utf-8 to allow extended characters")
                    return 'utf-8'

                return encoding
        except Exception as e:
            logger.warning(f"Error detecting encoding: {e}, falling back to utf-8")
            return 'utf-8'
    
    def detect_from_csv(self,
                       csv_path: str,
                       folder_name: Optional[str] = None,
                       csv_filename: Optional[str] = None) -> CsvMetadata:
        """
        Auto-detect schema from CSV file
        
        Args:
            csv_path: Path to CSV file
            folder_name: Folder name to use for schema detection (if provided)
            csv_filename: Original CSV filename to use for table naming (optional)
            
        Returns:
            CsvMetadata object with auto-detected schema
        """
        csv_path = Path(csv_path)
        
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")
        
        logger.info(f"Auto-detecting schema from: {csv_path}")

        try:
            # Detect encoding
            encoding = self._detect_encoding(str(csv_path))

            # Build ordered list of encodings to try, including Greek encodings
            encodings_to_try = []
            for enc in [encoding, 'utf-8', 'windows-1253', 'iso-8859-7', 'latin-1']:
                if enc and enc not in encodings_to_try:
                    encodings_to_try.append(enc)

            # Read CSV (first row has headers) with fallback encodings
            df = None
            for enc in encodings_to_try:
                try:
                    df = pd.read_csv(
                        csv_path,
                        nrows=self.sample_size,
                        dtype=str,
                        encoding=enc,
                        low_memory=False
                    )
                    encoding = enc
                    break
                except UnicodeDecodeError:
                    logger.warning(f"Encoding '{enc}' failed for {csv_path}; trying next fallback")

            if df is None:
                raise UnicodeDecodeError("encoding", b"", 0, 1, "All encoding attempts failed")
            
            # Generate table name from original filename when available
            name_source = csv_filename or csv_path.name
            table_name = self._normalize_name(Path(name_source).stem)
            schema_name = self._extract_schema_from_folder(folder_name) if folder_name else None
            
            # Get column names and auto-detect types
            columns = []
            for col_name in df.columns:
                col_type = self._detect_column_type(df[col_name])
                logger.debug(f"{col_name=} , {col_type=}")
                columns.append(ColumnDefinition(
                    name=col_name,
                    type=col_type,
                    description=f"Column {col_name}",
                    required=False
                ))
            
            # Get row count with proper encoding
            # Read full file for row count using same fallback encodings
            row_count = None
            for enc in encodings_to_try:
                try:
                    row_count = len(pd.read_csv(
                        csv_path,
                        encoding=enc,
                        dtype=str,
                        low_memory=False
                    ))
                    encoding = enc
                    break
                except UnicodeDecodeError:
                    logger.warning(f"Row count read failed with '{enc}' for {csv_path}; trying next fallback")

            if row_count is None:
                raise UnicodeDecodeError("encoding", b"", 0, 1, "All encoding attempts failed")
            
            # Create metadata
            metadata = CsvMetadata(
                table_name=table_name,
                title=self._humanize_name(table_name),
                description=f"Data from {csv_path.name}",
                columns=columns,
                schema_name=schema_name,
                row_count=row_count,
                column_count=len(columns),
                encoding=encoding
            )
            
            logger.info(f"✓ Auto-detected schema: table={metadata.table_name}, "
                       f"schema={metadata.schema_name}, columns={len(columns)}, "
                       f"rows={row_count}")
            
            return metadata
            
        except Exception as e:
            logger.error(f"Error detecting schema from {csv_path}: {e}")
            raise
    
    def _detect_column_type(self, series: pd.Series) -> str:
        """
        Detect column type from pandas Series
        
        Args:
            series: Pandas Series with sample data (as strings)
            
        Returns:
            Detected type: 'integer', 'numeric', 'boolean', 'timestamp', 'date', or 'string'
        """
        # Remove NaN/None values and NA-like strings.
        # Extended list covers common fisheries/CPUE "no data" indicators
        # (e.g. "--", ".", "x" for suppressed/missing catch values).
        NULL_LIKE_VALUES = [
            "NA", "N/A", "na", "n/a", "null", "NULL", "", "<NA>",
            "--", "-", ".", "x", "X", "nd", "ND", "n.d.", "N.D.",
            "n.a.", "N.A.", "#N/A", "#NA",
        ]
        non_null = series.replace(NULL_LIKE_VALUES, pd.NA).infer_objects(copy=False)
        non_null = non_null.dropna()
        
        if len(non_null) == 0:
            return 'string'  # Default if all null
        
        # Sample the dataset
        sample = non_null.sample(frac=0.2, random_state=42).astype(str)
        
        # Try integer
        if self._is_integer_column(sample):
            logger.debug(f"Detected INTEGER column")
            return 'integer'
        
        # Try numeric (float)
        if self._is_numeric_column(sample):
            logger.debug(f"Detected NUMERIC column")
            return 'numeric'
        
        # Try boolean
        if self._is_boolean_column(sample):
            logger.debug(f"Detected BOOLEAN column")
            return 'boolean'
        
        # Try timestamp
        if self._is_timestamp_column(sample):
            logger.debug(f"Detected TIMESTAMP column")
            return 'timestamp'
        
        # Try date
        if self._is_date_column(sample):
            logger.debug(f"Detected DATE column")
            return 'date'
        
        # Default to string
        logger.debug(f"Detected STRING column")
        return 'string'
    
    def _is_integer_column(self, sample: pd.Series) -> bool:
        """Check if column contains integers"""
        try:
            # Try to convert all values to int
            for val in sample:
                if val.strip():  # Skip empty strings
                    int(val)
            return True
        except (ValueError, AttributeError):
            return False
    
    def _is_numeric_column(self, sample: pd.Series) -> bool:
        """Check if column contains numeric values (float)"""
        try:
            for val in sample:
                if val.strip():  # Skip empty strings
                    float(val)
            return True
        except (ValueError, AttributeError):
            return False
    
    def _is_boolean_column(self, sample: pd.Series) -> bool:
        """Check if column contains boolean values"""
        bool_values = {'true', 'false', 'yes', 'no', '0', '1', 't', 'f', 'y', 'n'}
        try:
            for val in sample:
                if val.strip().lower() not in bool_values:
                    return False
            return True
        except (ValueError, AttributeError):
            return False
    
    def _is_timestamp_column(self, sample: pd.Series) -> bool:
        """Check if column contains timestamps"""
        timestamp_patterns = [
            r'^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}',  # YYYY-MM-DD HH:MM:SS
            r'^\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}',  # YYYY/MM/DD HH:MM:SS
            r'^\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2}:\d{2}',  # MM-DD-YYYY HH:MM:SS
        ]
        
        try:
            for val in sample:
                matched = False
                for pattern in timestamp_patterns:
                    if re.match(pattern, val.strip()):
                        matched = True
                        break
                if not matched and val.strip():
                    return False
            return True
        except (ValueError, AttributeError):
            return False
    
    def _is_date_column(self, sample: pd.Series) -> bool:
        """Check if column contains dates (not timestamps)"""
        date_patterns = [
            r'^\d{4}-\d{2}-\d{2}$',        # YYYY-MM-DD
            r'^\d{4}/\d{2}/\d{2}$',        # YYYY/MM/DD
            r'^\d{2}-\d{2}-\d{4}$',        # MM-DD-YYYY
            r'^\d{2}/\d{2}/\d{4}$',        # MM/DD/YYYY
        ]
        
        try:
            for val in sample:
                matched = False
                for pattern in date_patterns:
                    if re.match(pattern, val.strip()):
                        matched = True
                        break
                if not matched and val.strip():
                    return False
            return True
        except (ValueError, AttributeError):
            return False
    
    def _normalize_name(self, name: str) -> str:
        """
        Normalize name for use as table name

        Args:
            name: Original name (filename or folder name)

        Returns:
            Normalized name (lowercase, underscores, max 100 chars)
        """
        # Remove common prefixes like "input/" or temp folder patterns
        name = re.sub(r'^(input|tmp|temp|minio_csv)[\/_\-]', '', name, flags=re.IGNORECASE)

        # Remove random hash patterns like "_abc123xyz"
        name = re.sub(r'_[a-z0-9]{8,12}$', '', name)

        # Remove leading numbers with dots/underscores (e.g., "1_", "1.1_")
        name = re.sub(r'^[\d._\-\s]+', '', name)

        # Replace special separators with underscores
        name = re.sub(r'[\s\-\.]+', '_', name)

        # Remove parentheses, brackets, and other special chars
        name = re.sub(r'[^\w_]', '_', name)

        # Replace multiple underscores with single
        name = re.sub(r'_+', '_', name)

        # Remove leading/trailing underscores
        name = name.strip('_')

        # Lowercase
        name = name.lower()

        # Limit to 100 chars
        name = name[:100]

        return name or 'data'  # Fallback if empty
    
    def _extract_schema_from_folder(self, folder_path: str) -> Optional[str]:
        """
        Extract schema name from folder path
        Uses first folder level after /raw/ as schema name
        
        Args:
            folder_path: Full folder path
            
        Returns:
            Schema name or None
        """
        try:
            # Convert to Path
            path = Path(folder_path)
            
            # Get all parts of the path
            parts = path.parts
            
            # Find /raw/ index if it exists
            if 'raw' in parts:
                idx = parts.index('raw')
                # Take the next folder as schema
                if idx + 1 < len(parts):
                    schema = self._normalize_name(parts[idx + 1])
                    logger.debug(f"Extracted schema from folder: {schema}")
                    return schema
            
            return None
        except Exception as e:
            logger.warning(f"Could not extract schema from folder path: {e}")
            return None
    
    def _humanize_name(self, name: str) -> str:
        """
        Convert underscore-separated name to human-readable title
        
        Args:
            name: Normalized name (e.g., 'fao_landings_data')
            
        Returns:
            Human-readable title (e.g., 'FAO Landings Data')
        """
        # Split by underscore
        words = name.split('_')
        
        # Capitalize each word
        words = [word.capitalize() for word in words]
        
        # Join with spaces
        title = ' '.join(words)
        
        return title


# Example usage
if __name__ == "__main__":
    import sys
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    if len(sys.argv) > 1:
        csv_file = sys.argv[1]
        folder_name = sys.argv[2] if len(sys.argv) > 2 else None
        
        detector = CsvSchemaDetector()
        metadata = detector.detect_from_csv(csv_file, folder_name)
        
        print("\n" + "="*80)
        print("AUTO-DETECTED SCHEMA")
        print("="*80)
        print(f"Table Name: {metadata.table_name}")
        print(f"Schema: {metadata.schema_name}")
        print(f"Title: {metadata.title}")
        print(f"Description: {metadata.description}")
        print(f"Rows: {metadata.row_count}")
        print(f"Columns: {metadata.column_count}")
        print("\nColumns:")
        for col in metadata.columns:
            print(f"  - {col.name} ({col.type}): {col.description}")
        print("="*80)
    else:
        print("Usage: python csv_schema_detector.py <csv_file> [folder_name]")
