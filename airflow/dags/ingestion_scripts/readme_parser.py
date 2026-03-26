"""
README Parser for SURIMI DataLab
Extracts schema, metadata, and table definitions from README.txt files
"""

import re
import json
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class ColumnDefinition:
    """Column metadata extracted from README"""
    name: str
    type: str
    description: str
    required: bool = False


@dataclass
class ReadmeMetadata:
    """Complete metadata extracted from README"""
    table_name: str
    title: str
    description: str
    columns: List[ColumnDefinition]
    source: Optional[str] = None
    temporal_coverage: Optional[Dict] = None
    spatial_coverage: Optional[str] = None
    citation: Optional[str] = None
    provenance: Optional[str] = None
    primary_keys: Optional[List[str]] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary, handling dataclass nesting"""
        data = asdict(self)
        data['columns'] = [asdict(col) for col in self.columns]
        return data


class ReadmeParser:
    """Parse README.txt files and extract schema and metadata"""
    
    # Flexible schema section headers
    SCHEMA_HEADERS = [
        r"^schema\s*(?:\([^)]*\))?\s*$",      # "Schema" or "Schema (anything)"
        r"^table\s+structure",                  # "Table Structure"
        r"^data\s+structure",                   # "Data Structure"
        r"^columns\s+definition",               # "Columns Definition"
        r"^fields\s*(?:\([^)]*\))?\s*$",       # "Fields" or "Fields (anything)"
    ]

    # Primary key section headers
    PRIMARY_KEY_HEADERS = [
        r"^primary\s+key",
        r"^unique\s+identifier",
        r"^key\s+columns",
    ]
    
    # Type mappings for normalization
    TYPE_MAPPING = {
        # String variations
        'string': 'string', 'str': 'string', 'varchar': 'string',
        'text': 'string', 'char': 'string', 'character': 'string',
        
        # Numeric variations
        'numeric': 'numeric', 'number': 'numeric', 'float': 'numeric',
        'decimal': 'numeric', 'double': 'numeric', 'real': 'numeric',
        
        # Integer variations
        'integer': 'integer', 'int': 'integer', 'bigint': 'integer',
        'smallint': 'integer', 'long': 'integer', 'int64': 'integer',
        'int32': 'integer',
        
        # Boolean variations
        'boolean': 'boolean', 'bool': 'boolean',
        
        # Datetime variations
        'timestamp': 'timestamp', 'datetime': 'timestamp',
        'date': 'date', 'time': 'time',
    }
    
    def __init__(self):
        """Initialize parser"""
        self.compiled_headers = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.SCHEMA_HEADERS
        ]
        self.compiled_pk_headers = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.PRIMARY_KEY_HEADERS
        ]
    
    def parse(self, readme_path: str, csv_filename: Optional[str] = None) -> ReadmeMetadata:
        """
        Parse README file and extract metadata

        Args:
            readme_path: Path to README.txt file
            csv_filename: Optional CSV filename to match against multi-dataset READMEs

        Returns:
            ReadmeMetadata object

        Raises:
            FileNotFoundError: If README doesn't exist
            ValueError: If README format is invalid
        """
        readme_path = Path(readme_path)
        if not readme_path.exists():
            raise FileNotFoundError(f"README not found: {readme_path}")

        # Read file with encoding detection
        content = self._read_file_safe(readme_path)

        # Check if this is a multi-dataset README
        if self._is_multi_dataset_readme(content):
            return self._parse_multi_dataset(content, csv_filename, readme_path)

        # Extract sections
        title = self._extract_title(content)
        summary = self._extract_section(content, r"^summary\s*$", r"^provenance\s*$")
        temporal = self._extract_temporal_coverage(content)
        spatial = self._extract_spatial_coverage(content)
        provenance = self._extract_section(content, r"^provenance\s*$", r"^methodology\s*$")
        citation = self._extract_section(content, r"^citation\s*$")

        # Extract schema
        columns = self._extract_columns(content)

        # Extract primary keys
        primary_keys = self._extract_primary_keys(content, columns)

        # Determine table name (from title, with fallback)
        table_name = self._table_name_from_title(title)

        return ReadmeMetadata(
            table_name=table_name,
            title=title,
            description=summary,
            columns=columns,
            source=self._extract_source(provenance),
            temporal_coverage=temporal,
            spatial_coverage=spatial,
            citation=citation,
            provenance=provenance,
            primary_keys=primary_keys,
        )

    def _is_multi_dataset_readme(self, content: str) -> bool:
        """
        Check if README contains multiple dataset schemas

        Returns True if it finds patterns like:
        - "Dataset: 1. Name"
        - "Dataset 2. Name"
        """
        # Look for "Dataset:" or "Dataset N." patterns
        pattern = r"^Dataset\s*:?\s*\d+\.?\s+.+$"
        matches = re.findall(pattern, content, re.MULTILINE | re.IGNORECASE)
        return len(matches) >= 2  # At least 2 datasets

    def _parse_multi_dataset(self, content: str, csv_filename: Optional[str],
                             readme_path: Path) -> ReadmeMetadata:
        """
        Parse multi-dataset README and extract schema for specific CSV file

        Args:
            content: README content
            csv_filename: CSV filename to match (e.g., "1_North.Sea.UnagTrawlBiol.HH.csv")
            readme_path: Path to README file

        Returns:
            ReadmeMetadata for the matched dataset
        """
        # Extract common metadata (title, summary, etc.)
        title = self._extract_title(content)
        summary = self._extract_section(content, r"^summary\s*$", r"^folders\s*$")
        if not summary:
            summary = self._extract_section(content, r"^summary\s*$", r"^provenance\s*$")
        temporal = self._extract_temporal_coverage(content)
        spatial = self._extract_spatial_coverage(content)
        provenance = self._extract_section(content, r"^provenance\s*$", r"^schema\s*$")
        citation = self._extract_section(content, r"^citation\s*$")

        # Split content into datasets
        datasets = self._split_into_datasets(content)

        if not datasets:
            raise ValueError("Could not parse datasets from multi-dataset README")

        # Match CSV filename to dataset
        matched_dataset = None
        if csv_filename:
            matched_dataset = self._match_csv_to_dataset(csv_filename, datasets)

        if not matched_dataset:
            # Default to first dataset if no match
            matched_dataset = datasets[0]

        # Extract columns from matched dataset
        columns = self._extract_columns_from_dataset(matched_dataset['content'])

        # Extract primary keys
        primary_keys = self._extract_primary_keys(matched_dataset['content'], columns)

        # Table name from dataset name or CSV filename
        if csv_filename:
            table_name = self._table_name_from_csv_filename(csv_filename)
        else:
            table_name = self._table_name_from_title(matched_dataset['name'])

        return ReadmeMetadata(
            table_name=table_name,
            title=f"{title} - {matched_dataset['name']}",
            description=summary or matched_dataset.get('description', ''),
            columns=columns,
            source=self._extract_source(provenance),
            temporal_coverage=temporal,
            spatial_coverage=spatial,
            citation=citation,
            provenance=provenance,
            primary_keys=primary_keys,
        )

    def _split_into_datasets(self, content: str) -> List[Dict]:
        """
        Split multi-dataset README into individual dataset sections

        Returns list of dicts with keys: 'number', 'name', 'content'
        """
        lines = content.split('\n')
        datasets = []

        # Pattern: "Dataset: 1. Name" or "Dataset 2. Name"
        dataset_pattern = re.compile(r"^Dataset\s*:?\s*(\d+)\.?\s+(.+)$", re.IGNORECASE)

        # First, find all dataset header positions
        dataset_headers = []
        for i, line in enumerate(lines):
            match = dataset_pattern.match(line.strip())
            if match:
                dataset_number = int(match.group(1))
                dataset_name = match.group(2).strip()
                dataset_headers.append({
                    'number': dataset_number,
                    'name': dataset_name,
                    'line_index': i
                })

        # Now extract content for each dataset (from its header to the next header)
        for idx, header in enumerate(dataset_headers):
            start_line = header['line_index'] + 1  # Start after the header line

            # Determine end line (next dataset header or end of file)
            if idx + 1 < len(dataset_headers):
                end_line = dataset_headers[idx + 1]['line_index']
            else:
                end_line = len(lines)

            # Extract content lines for this dataset
            content_lines = lines[start_line:end_line]

            datasets.append({
                'number': header['number'],
                'name': header['name'],
                'start_line': header['line_index'],
                'content_lines': content_lines,
                'content': '\n'.join(content_lines)
            })

        return datasets

    def _match_csv_to_dataset(self, csv_filename: str, datasets: List[Dict]) -> Optional[Dict]:
        """
        Match CSV filename to appropriate dataset

        Examples:
        - "1_North.Sea.UnagTrawlBiol.HH.csv" → Dataset 1 (HH)
        - "2_North.Sea.UnagTrawlBiol.HL.csv" → Dataset 2 (HL)
        - "North.Sea.UnagTrawlBiol.HH.csv" → Dataset with "HH" in name
        """
        # Extract key parts from filename
        filename_lower = csv_filename.lower()

        # Try to extract number prefix (e.g., "1_" → 1)
        number_match = re.match(r'^(\d+)_', csv_filename)
        if number_match:
            file_number = int(number_match.group(1))
            # Find dataset with matching number
            for dataset in datasets:
                if dataset['number'] == file_number:
                    return dataset

        # Try to match by acronym in filename (HH, HL, CA, etc.)
        # Common dataset acronyms
        acronyms = ['HH', 'HL', 'CA', 'CPUE', 'SweptArea']
        for acronym in acronyms:
            if acronym.lower() in filename_lower or f'.{acronym.lower()}.' in filename_lower:
                # Find dataset with this acronym in name
                for dataset in datasets:
                    if acronym.lower() in dataset['name'].lower():
                        return dataset

        # Try partial name matching
        # Extract meaningful parts of filename
        filename_parts = re.findall(r'[A-Za-z]+', csv_filename)

        best_match = None
        best_score = 0

        for dataset in datasets:
            dataset_name_lower = dataset['name'].lower()
            score = sum(1 for part in filename_parts if part.lower() in dataset_name_lower)

            if score > best_score:
                best_score = score
                best_match = dataset

        return best_match

    def _extract_columns_from_dataset(self, dataset_content: str) -> List[ColumnDefinition]:
        """
        Extract columns from a single dataset section

        Handles format:
        ColumnName (type): Description
        """
        columns = []

        # Pattern: "ColumnName (type): Description"
        column_pattern = r"^([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]+)\)\s*:\s*(.+)$"

        lines = dataset_content.split('\n')

        for line in lines:
            line = line.strip()

            # Skip empty lines and headers
            if not line or line.startswith('=') or line.startswith('-'):
                continue

            match = re.match(column_pattern, line)
            if match:
                col_name = match.group(1)
                col_type = match.group(2).strip()
                description = match.group(3).strip()

                # Normalize type
                normalized_type = self._normalize_type(col_type)

                columns.append(ColumnDefinition(
                    name=col_name,
                    type=normalized_type,
                    description=description,
                    required=False
                ))

        if not columns:
            raise ValueError("Could not extract any columns from schema section")

        return columns

    def _table_name_from_csv_filename(self, csv_filename: str) -> str:
        """
        Generate table name from CSV filename

        Examples:
        - "1_North.Sea.UnagTrawlBiol.HH.csv" → "north_sea_unag_trawl_biol_hh"
        - "Baltic.UnagTrawlBiol.HL.csv" → "baltic_unag_trawl_biol_hl"
        """
        # Remove .csv extension
        name = csv_filename
        if name.lower().endswith('.csv'):
            name = name[:-4]

        # Remove leading number and underscore
        name = re.sub(r'^\d+_', '', name)

        # Replace dots and special chars with underscores
        name = re.sub(r'[^a-zA-Z0-9]+', '_', name)

        # Convert to lowercase
        name = name.lower()

        # Remove leading/trailing underscores
        name = name.strip('_')

        # Limit length
        name = name[:100]

        return name if name else "table"

    def _read_file_safe(self, file_path: Path) -> str:
        """
        Read file with encoding detection
        Tries UTF-8 first, then falls back to other encodings
        """
        encodings = ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeEncodeError):
                continue
        
        # Last resort: read as binary and decode with errors='ignore'
        with open(file_path, 'rb') as f:
            return f.read().decode('utf-8', errors='ignore')
    
    def _extract_title(self, content: str) -> str:
        """Extract title from README"""
        # Look for "README - title" pattern or first line
        match = re.search(r"^README\s*[–-]?\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        # Try "Title" section
        match = re.search(r"^Title\s*$\n-+\n(.+?)$", content, re.MULTILINE | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        return "Untitled Dataset"
    
    def _find_schema_section(self, content: str) -> Tuple[int, int]:
        """
        Find schema section boundaries
        
        Returns:
            (start_line_index, end_line_index)
        """
        lines = content.split('\n')
        schema_start = None
        
        # Find schema section header
        for i, line in enumerate(lines):
            for pattern in self.compiled_headers:
                if pattern.match(line.strip()):
                    schema_start = i
                    break
            if schema_start is not None:
                break
        
        if schema_start is None:
            raise ValueError("Could not find schema section in README")
        
        # Find section end: next header (followed by ---, ===, or ___)
        schema_end = len(lines)
        for i in range(schema_start + 1, len(lines)):
            line = lines[i]
            
            # Check if next line is a separator
            if i + 1 < len(lines):
                next_line = lines[i + 1]
                # Since Citation is located at the end of the file, if it is a match stop there
                if re.match(r"^-{3,}|^={3,}|^_{3,}", next_line) or re.match(r"^citation\s*$",next_line.lower().strip().lstrip('*#-_')):
                    schema_end = i
                    break
        
        return schema_start, schema_end
    
    def _extract_columns(self, content: str) -> List[ColumnDefinition]:
        """
        Extract column definitions from schema section

        Handles formats:
        - column_name (type): description
        - column_name [type]: description
        - column_name {type}: description
        - 1. COLUMN_NAME: Description text...
        - 1994 … 2021 (type): description (year ranges - expands to individual columns)
        """
        start, end = self._find_schema_section(content)
        lines = content.split('\n')[start:end]
        schema_section = '\n'.join(lines)

        columns = []

        # Pattern 1: "- name (type): description" OR "name (type): description"
        # Allow optional bullet and compact "name(type)" formatting.
        dash_pattern = r"^(?:[-•]\s+)?([A-Za-z0-9_]+)\s*[(\[{]([^)\]}]+)[)\]}]\s*:\s*(.+)$"

        # Pattern 2: "1. COLUMN_NAME: Description text..." (numbered list)
        #numbered_pattern = r"^\d+\.\s+([A-Z_]+)\s*:\s*(.+?)(?:;|\.)\s*(.*)$"
        # Pattern 2: "1. column_name: Description..." or "1) column_name: ..."
        # Greedy description capture avoids splitting at internal periods (e.g. "N. ame")
        numbered_pattern = r"^\d+[.)]\s+([A-Za-z_]+)\s*:\s*(.+?)(?:;|\.)\s*(.*)$"

        # Pattern 3: "column_name: description" or "Column Name: description" (no explicit type)
        simple_pattern = r"^(?:[-•]\s+)?([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+)*)\s*:\s*(.+)$"

        # Pattern 4: "column_name" (bare column names)
        bare_pattern = r"^(?:[-•]\s+)?([A-Za-z0-9_]+)$"

        # Pattern 5: Year range: "- 1994 … 2021 (type): description" or "1. 1994 … 2021 (type): description"
        # Matches:
        # - "- 1994 … 2021 (numeric): CPUE for that year"
        # - "1. 1994 … 2021 (numeric): CPUE for that year"
        # - "1994 … 2021 (numeric): CPUE for that year" (no prefix)
        year_range_pattern = r"^(?:(?:[-•]\s+)|(?:\d+\.\s+))?(\d{4})\s*(?:…|\.\.\.|-)\s*(\d{4})\s*[(\[{]([^)\]}]+)[)\]}]\s*:\s*(.+)$"

        header_tokens = {"schema", "columns", "column", "fields", "data", "table"}

        for line in schema_section.split('\n'):
            line = line.strip()

            # Try year range pattern first (Pattern 5)
            match = re.match(year_range_pattern, line)
            if match:
                start_year = int(match.group(1))
                end_year = int(match.group(2))
                col_type = match.group(3).strip()
                description = match.group(4).strip()

                # Normalize type
                normalized_type = self._normalize_type(col_type)

                # Generate columns for each year in the range
                for year in range(start_year, end_year + 1):
                    columns.append(ColumnDefinition(
                        name=str(year),
                        type=normalized_type,
                        description=description,
                        required=False
                    ))
                continue

            # Try dash/inline schema format
            match = re.match(dash_pattern, line)
            if match:
                col_name = match.group(1)
                col_type = match.group(2).strip()
                description = match.group(3).strip()

                # Normalize type
                normalized_type = self._normalize_type(col_type)

                # Check if marked as required with ★
                required = '★' in line

                columns.append(ColumnDefinition(
                    name=col_name.lower(),
                    type=normalized_type,
                    description=description,
                    required=required
                    ))
                continue

            # Try numbered format (supports "1." and "1)")
            elif re.match(r'^\d+[.)]', line):
                match = re.match(numbered_pattern, line)
                if match:
                    col_name = match.group(1)
                    # First sentence usually contains type info
                    first_part = match.group(2).strip()
                    rest = match.group(3).strip()
                    description = f"{first_part}. {rest}".strip()

                    # Infer type from description or default to string
                    col_type = self._infer_type_from_description(description)

                    # Check if "missing values not allowed" → required
                    required = 'missing values not allowed' in description.lower()

                    columns.append(ColumnDefinition(
                        name=col_name.lower(),
                        type=col_type,
                        description=description,
                        required=required
                    ))
                    continue

            # Try simple "name: description" format (no explicit type)
            match = re.match(simple_pattern, line)
            if match:
                col_name = match.group(1)
                description = match.group(2).strip()
                col_type = self._infer_type_from_description(description)

                columns.append(ColumnDefinition(
                    name=col_name.lower(),
                    type=col_type,
                    description=description,
                    required=False
                ))
                continue

            # Try bare column name (no description or type)
            match = re.match(bare_pattern, line)
            if match:
                col_name = match.group(1)
                if col_name.lower() in header_tokens:
                    continue
                columns.append(ColumnDefinition(
                    name=col_name.lower(),
                    type='string',
                    description="",
                    required=False
                ))
                continue

        if not columns:
            raise ValueError("Could not extract any columns from schema section")

        return columns
    
    def _infer_type_from_description(self, description: str) -> str:
        """
        Infer SQL type from description text

        Examples:
        - "Four digits (e.g. 2019)" → integer
        - "in tonnes" → numeric
        - "in euro" → numeric
        - Default → string
        """
        desc_lower = description.lower()

        # Remove boilerplate phrases that include "values" but don't imply numeric type.
        # This avoids misclassifying columns like SPECIES as numeric due to
        # "missing values not allowed".
        for phrase in ("missing values not allowed", "missing values are not allowed", "missing values"):
            desc_lower = desc_lower.replace(phrase, "")

        # Look for numeric indicators
        if any(kw in desc_lower for kw in ['tonnes', 'euro', 'value', 'weight', 'precision to', 'decimal']):
            return 'numeric'

        # Look for integer indicators
        if any(kw in desc_lower for kw in ['four digits', 'year', 'quarter']):
            return 'integer'

        # Default to string/varchar
        return 'string'

    def _normalize_type(self, type_str: str) -> str:
        """
        Normalize type string to standard format

        Examples:
        - "VARCHAR" → "string"
        - "DECIMAL" → "numeric"
        - "INT" → "integer"
        """
        type_lower = type_str.lower().strip()
        return self.TYPE_MAPPING.get(type_lower, 'string')
    
    def _extract_section(self, content: str, start_pattern: str, 
                        end_pattern: Optional[str] = None) -> Optional[str]:
        """
        Extract content between two section headers
        
        Args:
            content: Full README content
            start_pattern: Regex for start header
            end_pattern: Regex for end header (optional)
            
        Returns:
            Section content or None if not found
        """
        lines = content.split('\n')
        
        # Find start
        start_idx = None
        for i, line in enumerate(lines):
            if re.search(start_pattern, line, re.IGNORECASE):
                start_idx = i
                break
        
        if start_idx is None:
            return None
        
        # Skip header and separator
        content_start = start_idx + 1
        if content_start < len(lines) and re.match(r"^-{3,}|^={3,}|^_{3,}", lines[content_start]):
            content_start += 1
        
        # Find end
        content_end = len(lines)
        if end_pattern:
            for i in range(content_start, len(lines)):
                if re.search(end_pattern, lines[i], re.IGNORECASE):
                    content_end = i
                    break
        
        section_lines = lines[content_start:content_end]
        section_text = '\n'.join(section_lines).strip()
        
        return section_text if section_text else None
    
    def _extract_temporal_coverage(self, content: str) -> Optional[Dict]:
        """Extract temporal coverage (years, dates)"""
        temporal_section = self._extract_section(
            content, 
            r"^temporal.*coverage",
            r"^spatial.*coverage"
        )
        
        if not temporal_section:
            return None
        
        # Look for year ranges: "1970-2022", "2020 to 2025", etc.
        year_match = re.search(r"(\d{4})\s*(?:to|-|–)\s*(\d{4})", temporal_section)
        
        if year_match:
            return {
                'start_year': int(year_match.group(1)),
                'end_year': int(year_match.group(2))
            }
        
        return None
    
    def _extract_spatial_coverage(self, content: str) -> Optional[str]:
        """Extract spatial coverage (geographic area)"""
        spatial_section = self._extract_section(
            content,
            r"^spatial.*coverage",
            r"^methodology"
        )
        
        if spatial_section:
            # Get first line or first sentence
            first_line = spatial_section.split('\n')[0]
            return first_line.strip()
        
        return None
    
    def _extract_source(self, provenance_text: Optional[str]) -> Optional[str]:
        """Extract data source from provenance section"""
        if not provenance_text:
            return None
        
        # Look for "Data source:" or "Source:"
        match = re.search(r"(?:data\s+)?source\s*:\s*(.+?)(?:\n|$)", 
                         provenance_text, re.IGNORECASE)
        
        if match:
            return match.group(1).strip()
        
        # Return first line of provenance as fallback
        return provenance_text.split('\n')[0].strip()
    
    def _extract_primary_keys(self, content: str, columns: List[ColumnDefinition]) -> Optional[List[str]]:
        """
        Extract primary key column names from README

        Looks for:
        - Explicit "Primary Key:" section
        - Columns marked with ★ or (PK) in schema
        - Auto-detection based on column names (id, code, etc.)
        """
        # Method 1: Look for explicit primary key section
        pk_section = None
        lines = content.split('\n')

        for i, line in enumerate(lines):
            for pattern in self.compiled_pk_headers:
                if pattern.match(line.strip()):
                    # Found primary key section
                    # Get next few lines
                    pk_lines = lines[i+1:i+5]
                    pk_section = '\n'.join(pk_lines)
                    break
            if pk_section:
                break

        if pk_section:
            # Extract column names from the section
            # Format: "- column_name" or "column_name, other_column"
            pk_columns = []
            for line in pk_section.split('\n'):
                line = line.strip()
                if not line or line.startswith('-'):
                    # Extract column names
                    cols = re.findall(r'\b([a-z_]+)\b', line.lower())
                    pk_columns.extend([c for c in cols if c in [col.name for col in columns]])

            if pk_columns:
                return pk_columns

        # Method 2: Check for columns marked as primary key in schema
        # Look for ★ or (PK) markers
        pk_columns = []
        for col in columns:
            if '★' in col.description or '(pk)' in col.description.lower() or 'primary key' in col.description.lower():
                pk_columns.append(col.name)

        if pk_columns:
            return pk_columns

        # Method 3: Auto-detection based on column names
        # Common primary key column names
        pk_candidates = ['id', 'uuid', 'code', 'key']
        for col in columns:
            if col.name in pk_candidates or col.name.endswith('_id') or col.name.endswith('_code'):
                return [col.name]

        # Method 4: Use first few columns as composite key if they look like identifiers
        # For datasets like yours: country, year, quarter could form a composite key
        identifier_columns = []
        for col in columns[:5]:  # Check first 5 columns
            if any(kw in col.name for kw in ['country', 'year', 'quarter', 'date', 'region', 'area', 'species']):
                identifier_columns.append(col.name)
                if len(identifier_columns) >= 3:  # Max 3 columns for composite key
                    break

        if identifier_columns:
            return identifier_columns

        # No primary key found - will use all columns for deduplication
        return None

    def _table_name_from_title(self, title: str) -> str:
        """
        Convert title to valid table name

        Examples:
        - "Mediterranean & Black Sea Landings" → "mediterranean_black_sea_landings"
        - "FAO Area 37 Landings" → "fao_area_37_landings"
        """
        # Convert to lowercase
        name = title.lower()

        # Replace spaces and special chars with underscores
        name = re.sub(r'[^a-z0-9]+', '_', name)

        # Remove leading/trailing underscores
        name = name.strip('_')

        # Limit length
        name = name[:100]

        return name if name else "table"
    
    def save_metadata(self, metadata: ReadmeMetadata, output_path: str) -> None:
        """Save metadata as JSON for later reference"""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(metadata.to_dict(), f, indent=2, default=str)


# Example usage
if __name__ == "__main__":
    parser = ReadmeParser()
    
    # Test parsing
    readme_content = """README – Mediterranean & Black Sea Landings / Catches (FAO Area 37)
    ===================================================================

    Title
    -----
    Annual landings for FAO Area 37 (Mediterranean & Black Sea), disaggregated by country and FAO division.

    Summary
    -------
    This dataset provides annual capture production (landings/catches) for FAO Major Fishing Area 37.

    Temporal & Spatial Coverage
    ---------------------------
    - Years: 1970–2022.
    - Area: FAO Major Fishing Area 37 (Mediterranean & Black Sea).

    Methodology
    -----------
    Processing overview here.

    Schema
    -------------------
    Columns (snake_case):
    - fao_area (string): FAO Major Fishing Area code ("37").
    1. COUNTRY: According to the code list provided in Appendix 1; missing values not allowed.
    2. YEAR: Four digits (e.g. 2019); missing values not allowed.
    11) activity: The activity level indicator, denoted as follows: L = Low active; A = Active (normal and high). It isa used to provide an additional subordinate level of fleet definition according to the individual vessel activity characteristics where necessary. This approach enables the separate analysis the economic performance of the subsegments of vessels with low activity and those with normal and high activity
    - scient_name (string): Scientific name (UTF-8).
    4. VESSEL_LENGTH: According to the code list provided in Appendix 2; ‘NK’ if not known.
    8. TOTTRIPS: [integer] Number of fishing trips by the vessels in the fleet segment from a land location to a landing place, excluding non-fishing trips; ‘NK’ if not known.
    1. COUNTRY: According to the code list provided in Appendix 1; missing values not allowed.
    2. YEAR: Four digits (e.g. 2019); missing values not allowed.
    3. QUARTER: 1, 2, 3 or 4; missing values not allowed.

    Citation
    --------
    FAO. 2025. FishStat: GFCM capture production 1970-2022.
    """
    
    # Create temp file
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write(readme_content)
        temp_path = f.name
    
    try:
        metadata = parser.parse(temp_path)
        print(f"Table name: {metadata.table_name}")
        print(f"Title: {metadata.title}")
        print(f"Columns: {len(metadata.columns)}")
        for col in metadata.columns:
            print(f"  - {col.name} ({col.type}): {col.description}")
    finally:
        Path(temp_path).unlink()
