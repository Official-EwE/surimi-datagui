"""
CSV Matcher for SURIMI DataLab
Validates CSV structure against README schema
Order-independent, allows missing columns with NULLs
"""

import logging
from typing import List, Dict, Tuple, Optional
from difflib import SequenceMatcher
import pandas as pd

from readme_parser import ReadmeMetadata, ColumnDefinition


logger = logging.getLogger(__name__)


class MatchResult:
    """Result of CSV matching against README schema"""
    
    def __init__(self,
                 matches_schema: bool,
                 confidence: float,
                 issues: List[str],
                 column_mapping: Dict[str, str],
                 missing_columns: List[str],
                 extra_columns: List[str]):
        self.matches_schema = matches_schema
        self.confidence = confidence
        self.issues = issues
        self.column_mapping = column_mapping  # csv_col -> readme_col
        self.missing_columns = missing_columns
        self.extra_columns = extra_columns
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'matches_schema': self.matches_schema,
            'confidence': self.confidence,
            'issues': self.issues,
            'column_mapping': self.column_mapping,
            'missing_columns': self.missing_columns,
            'extra_columns': self.extra_columns
        }


class CSVMatcher:
    """Match CSV structure against README schema definition"""
    
    def __init__(self, fuzzy_threshold: float = 0.90):
        """
        Initialize matcher
        
        Args:
            fuzzy_threshold: Minimum similarity for fuzzy matching (0-1)
        """
        self.fuzzy_threshold = fuzzy_threshold
    
    def compare_structure(self,
                         csv_file: str,
                         readme_metadata: ReadmeMetadata) -> MatchResult:
        """
        Compare CSV structure against README schema
        
        Features:
        - Order-independent column matching
        - Allows missing columns (filled with NULL)
        - Allows extra columns (will be dropped)
        - Fuzzy matching for typos
        
        Args:
            csv_file: Path to CSV file
            readme_metadata: ReadmeMetadata object
            
        Returns:
            MatchResult object
        """
        try:
            # Read CSV header
            encodings_to_try = ['utf-8', 'windows-1253', 'iso-8859-7', 'latin-1']
            df = None
            for enc in encodings_to_try:
                try:
                    df = pd.read_csv(csv_file, nrows=0, encoding=enc)
                    break
                except UnicodeDecodeError:
                    logger.warning(f"Encoding '{enc}' failed when reading header for {csv_file}; trying next fallback")

            if df is None:
                raise UnicodeDecodeError("encoding", b"", 0, 1, "All encoding attempts failed for header read")
            csv_columns = df.columns.tolist()
            
            return self.compare_headers(csv_columns, readme_metadata)
            
        except Exception as e:
            logger.error(f"Error reading CSV: {e}")
            return MatchResult(
                matches_schema=False,
                confidence=0.0,
                issues=[f"Error reading CSV: {str(e)}"],
                column_mapping={},
                missing_columns=[],
                extra_columns=[]
            )
    
    def compare_headers(self,
                       csv_headers: List[str],
                       readme_metadata: ReadmeMetadata) -> MatchResult:
        """
        Compare CSV headers against README columns
        
        Args:
            csv_headers: CSV column names
            readme_metadata: ReadmeMetadata object
            
        Returns:
            MatchResult object
        """
        readme_columns = {col.name: col for col in readme_metadata.columns}
        readme_column_names = list(readme_columns.keys())
        
        issues = []
        column_mapping = {}
        missing_columns = []
        extra_columns = []
        
        # Find matches for README columns
        for readme_col in readme_column_names:
            match = self._find_matching_column(
                readme_col,
                csv_headers,
                column_mapping
            )
            
            if match:
                column_mapping[match] = readme_col
            else:
                missing_columns.append(readme_col)
                issues.append(f"Missing column: {readme_col}")
        
        # Find extra columns in CSV
        for csv_col in csv_headers:
            if csv_col not in column_mapping:
                extra_columns.append(csv_col)
        
        # Determine if schema matches
        matches_schema = len(missing_columns) == 0
        
        # Calculate confidence
        confidence = self._calculate_confidence(
            len(column_mapping),
            len(readme_column_names),
            len(extra_columns)
        )
        
        result = MatchResult(
            matches_schema=matches_schema,
            confidence=confidence,
            issues=issues,
            column_mapping=column_mapping,
            missing_columns=missing_columns,
            extra_columns=extra_columns
        )
        
        return result
    
    def _find_matching_column(self,
                             readme_col: str,
                             csv_headers: List[str],
                             already_mapped: Dict[str, str]) -> Optional[str]:
        """
        Find matching CSV column for README column
        Prefers exact match, then fuzzy match
        
        Args:
            readme_col: README column name to match
            csv_headers: Available CSV columns
            already_mapped: Columns already mapped
            
        Returns:
            Matching CSV column name or None
        """
        def normalize_common_typos(value: str) -> str:
            # Common OCR/typing swaps: zero vs letter O, one vs letter l.
            return value.replace('0', 'o').replace('1', 'l')

        # Available columns (not yet mapped)
        available = [col for col in csv_headers if col not in already_mapped]
        
        # Exact match (case-insensitive)
        for csv_col in available:
            if csv_col.lower() == readme_col.lower():
                return csv_col

        # Exact match after normalizing common typos (case-insensitive)
        readme_norm = normalize_common_typos(readme_col.lower())
        for csv_col in available:
            if normalize_common_typos(csv_col.lower()) == readme_norm:
                return csv_col
        
        # Fuzzy match
        best_match = None
        best_score = 0
        
        for csv_col in available:
            score = self._similarity(readme_col.lower(), csv_col.lower())
            if score > best_score and score >= self.fuzzy_threshold:
                best_score = score
                best_match = csv_col
        
        if best_match:
            logger.debug(f"Fuzzy matched {readme_col} → {best_match} ({best_score:.2%})")
            return best_match
        
        return None
    
    def _similarity(self, a: str, b: str) -> float:
        """
        Calculate string similarity (0-1)
        Uses SequenceMatcher ratio
        
        Args:
            a: First string
            b: Second string
            
        Returns:
            Similarity score 0-1
        """
        return SequenceMatcher(None, a, b).ratio()
    
    def _calculate_confidence(self,
                             matched_count: int,
                             expected_count: int,
                             extra_count: int) -> float:
        """
        Calculate confidence score (0-1)
        
        Formula:
        - All README columns matched: high confidence
        - Extra columns: slight penalty
        - Missing columns: major penalty
        
        Args:
            matched_count: Number of matched columns
            expected_count: Number of README columns
            extra_count: Number of extra columns
            
        Returns:
            Confidence score 0-1
        """
        if expected_count == 0:
            return 1.0
        
        # Base score: what fraction of README columns were found
        match_ratio = matched_count / expected_count
        
        # Penalty for extra columns (minor)
        extra_penalty = extra_count * 0.05
        
        confidence = max(0.0, min(1.0, match_ratio - extra_penalty))
        
        return confidence
    
    def reorder_dataframe(self,
                         df: pd.DataFrame,
                         match_result: MatchResult,
                         readme_metadata: ReadmeMetadata) -> Tuple[pd.DataFrame, List[str]]:
        """
        Reorder DataFrame columns to match README schema
        Add missing columns as NULLs
        
        Args:
            df: CSV DataFrame
            match_result: MatchResult from compare_structure
            readme_metadata: ReadmeMetadata object
            
        Returns:
            (reordered_df, list_of_added_columns)
        """
        readme_columns = [col.name for col in readme_metadata.columns]
        added_columns = []
        
        # Build new DataFrame with README column order
        new_data = {}
        
        for readme_col in readme_columns:
            # Find corresponding CSV column
            csv_col = None
            for csv_h, readme_h in match_result.column_mapping.items():
                if readme_h == readme_col:
                    csv_col = csv_h
                    break
            
            if csv_col and csv_col in df.columns:
                # Column exists in CSV
                new_data[readme_col] = df[csv_col]
            else:
                # Column missing: add as NULL
                new_data[readme_col] = pd.Series([None] * len(df), index=df.index)
                added_columns.append(readme_col)
        
        # Create new DataFrame with README column order
        df_reordered = pd.DataFrame(new_data)
        
        return df_reordered, added_columns
    
    def validate_types(self,
                      df: pd.DataFrame,
                      readme_metadata: ReadmeMetadata,
                      strict: bool = False) -> Tuple[bool, List[str]]:
        """
        Validate data types in CSV against README schema
        
        Args:
            df: DataFrame to validate
            readme_metadata: ReadmeMetadata object
            strict: If True, fail on type mismatch. If False, attempt coercion
            
        Returns:
            (is_valid, list_of_issues)
        """
        issues = []
        
        for col_def in readme_metadata.columns:
            if col_def.name not in df.columns:
                continue
            
            col_data = df[col_def.name]
            
            # Check type
            is_valid, message = self._validate_column_type(col_data, col_def)
            
            if not is_valid:
                issues.append(message)
                if strict:
                    return False, issues
        
        return len(issues) == 0, issues
    
    def _validate_column_type(self,
                             series: pd.Series,
                             col_def: ColumnDefinition) -> Tuple[bool, str]:
        """
        Validate a single column against its type definition
        
        Args:
            series: Pandas Series
            col_def: ColumnDefinition
            
        Returns:
            (is_valid, message)
        """
        # Skip if all null
        if series.isnull().all():
            return True, ""
        
        col_name = col_def.name
        col_type = col_def.type
        non_null = series.dropna()
        
        if col_type == 'string':
            # Check if can convert to string
            if not all(isinstance(x, (str, int, float)) for x in non_null):
                return False, f"{col_name}: Non-string values found"
            return True, ""
        
        elif col_type == 'numeric':
            # Check if can convert to numeric
            try:
                pd.to_numeric(non_null)
                return True, ""
            except:
                return False, f"{col_name}: Cannot convert to numeric"
        
        elif col_type == 'integer':
            # Check if integers
            try:
                numeric_vals = pd.to_numeric(non_null)
                if not all(x == int(x) for x in numeric_vals):
                    return False, f"{col_name}: Non-integer values found"
                return True, ""
            except:
                return False, f"{col_name}: Cannot convert to integer"
        
        elif col_type == 'boolean':
            # Check if boolean
            if not all(x in (0, 1, True, False, 'true', 'false', 'yes', 'no') 
                      for x in non_null):
                return False, f"{col_name}: Non-boolean values found"
            return True, ""
        
        elif col_type in ('timestamp', 'date'):
            # Check if datetime
            try:
                pd.to_datetime(non_null)
                return True, ""
            except:
                return False, f"{col_name}: Cannot convert to datetime"
        
        return True, ""


# Example usage
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    # Example README metadata
    from readme_parser import ReadmeMetadata, ColumnDefinition
    
    readme = ReadmeMetadata(
        table_name="test_table",
        title="Test Table",
        description="Test",
        columns=[
            ColumnDefinition("id", "integer", "ID"),
            ColumnDefinition("name", "string", "Name"),
            ColumnDefinition("value", "numeric", "Value"),
        ]
    )
    
    # Example CSV headers
    csv_headers = ["id", "name", "value", "extra_col"]
    
    matcher = CSVMatcher()
    result = matcher.compare_headers(csv_headers, readme)
    
    print(f"Matches schema: {result.matches_schema}")
    print(f"Confidence: {result.confidence:.2%}")
    print(f"Issues: {result.issues}")
    print(f"Missing: {result.missing_columns}")
    print(f"Extra: {result.extra_columns}")
