"""
Data Formatter Module for OTIF Stage Calculation Engine
========================================================

This module formats and standardizes data from the data_fetcher output.
Creates "primary datapoints" with consistent formatting for downstream processing.
No business logic - pure data standardization and formatting only.
"""

import pandas as pd
import numpy as np
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple


class DataFormatter:
    """
    Handles all data formatting and standardization operations.
    Adaptive design to handle new columns without code changes.
    """
    
    def __init__(self, debug: bool = False):
        """
        Initialize the DataFormatter.
        
        Args:
            debug (bool): Enable debug mode for detailed logging
        """
        self.debug = debug
        
        # Define known date columns - can be extended
        self.date_columns = [
            'prd', 'first_prd', 'planned_prd', 'accepted_prd', 'confirmed_crd',
            'quality_control_date', 'FOB Date', 'SPD', 'Actual pick-up date',
            'Gate In Date', 'Actual Shipping Date', 'Actual Pickup',
            'Actual Shipping Date3', 'Actual Arrival Date', 'Actual Delivery Date',
            'Expected Arrival Date', 'date_created'
        ]
        
        # Define payment terms patterns for extraction only
        self.payment_patterns = {
            'PI': [r'(\d+)\s*%?\s*PI', r'PI\s*[:=]?\s*(\d+)\s*%?'],
            'CI': [r'(\d+)\s*%?\s*CI', r'CI\s*[:=]?\s*(\d+)\s*%?'],
            'BL': [r'(\d+)\s*%?\s*BL', r'BL\s*[:=]?\s*(\d+)\s*%?']
        }
        
        # Define numeric columns - can be extended
        self.numeric_columns = [
            'quantity', 'quantity_fulfilled/received', 'quantity_on_shipments',
            'quantity_billed', 'item_rate', 'item_rate_eur', 'amount_foreign_currency',
            'Pending Units', 'Pending Value'
        ]
        
        # Integer columns (should not have decimals)
        self.integer_columns = [
            'quantity', 'quantity_fulfilled/received', 'quantity_on_shipments',
            'quantity_billed', 'Pending Units'
        ]
    
    def debug_print(self, message: str, data: Optional[any] = None):
        """
        Print debug messages if debug mode is enabled.
        
        Args:
            message (str): Debug message to print
            data (Optional[any]): Additional data to display
        """
        if self.debug:
            print(f"[DATA_FORMATTER] {message}")
            if data is not None:
                print(f"  → {data}")
    
    def format_all_data(self, df: pd.DataFrame, mappings: Dict) -> Tuple[pd.DataFrame, Dict]:
        """
        Main entry point for data formatting.
        Applies all formatting rules to the dataframe.
        
        Args:
            df (pd.DataFrame): Raw data from data_fetcher
            mappings (Dict): Additional mappings from data_fetcher
            
        Returns:
            Tuple[pd.DataFrame, Dict]: Formatted dataframe and updated mappings
        """
        self.debug_print("Starting data formatting process...")
        self.debug_print(f"Input dataframe shape: {df.shape}")
        
        # Make a copy to avoid modifying original
        formatted_df = df.copy()
        
        # Step 1: Standardize null values first
        formatted_df = self.standardize_null_values(formatted_df)
        
        # Step 2: Format date columns
        formatted_df = self.format_date_columns(formatted_df)
        
        # Step 3: Extract payment terms (pure extraction, no business logic)
        formatted_df = self.extract_payment_terms(formatted_df)
        
        # Step 4: Format numeric columns
        formatted_df = self.format_numeric_columns(formatted_df)
        
        # Step 5: Validate composite keys exist
        formatted_df = self.validate_composite_keys(formatted_df)
        
        # Step 6: Clean string columns
        formatted_df = self.clean_string_columns(formatted_df)
        
        self.debug_print(f"Formatting complete. Output shape: {formatted_df.shape}")
        
        return formatted_df, mappings
    
    def standardize_null_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize all null/empty values across the dataframe.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with standardized null values
        """
        self.debug_print("Standardizing null values...")
        
        # Count nulls before
        null_count_before = df.isnull().sum().sum()
        
        # Replace various null representations with empty string
        null_values = ["None", "none", "NaN", "nan", "null", "Null", "NA", "N/A", "n/a"]
        df = df.replace(null_values, "")
        
        # Fill actual NaN values with empty string
        df = df.fillna("")
        
        null_count_after = df.isnull().sum().sum()
        self.debug_print(f"Null values standardized: {null_count_before} → {null_count_after}")
        
        return df
    
    def format_date_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Convert all date columns to datetime objects.
        Handles multiple date formats adaptively.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with formatted date columns
        """
        self.debug_print("Formatting date columns...")
        
        formatted_count = 0
        failed_columns = []
        
        # Process each potential date column
        for col in self.date_columns:
            if col in df.columns:
                # Skip if already datetime
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    self.debug_print(f"  {col}: Already datetime")
                    continue
                    
                original_non_empty = (df[col].notna()) & (df[col] != "")
                non_empty_count = original_non_empty.sum()
                
                if non_empty_count > 0:
                    # Try pandas to_datetime (handles many formats automatically)
                    try:
                        df[col] = pd.to_datetime(df[col], errors='coerce')
                        formatted_count += 1
                        
                        if self.debug:
                            successful = df[col].notna().sum()
                            if successful < non_empty_count:
                                self.debug_print(
                                    f"  {col}: {successful}/{non_empty_count} dates parsed"
                                )
                            else:
                                self.debug_print(f"  {col}: All {successful} dates parsed successfully")
                    except Exception as e:
                        failed_columns.append(col)
                        self.debug_print(f"  Warning: Could not parse {col}: {str(e)}")
        
        # Auto-discover date columns by name pattern
        date_pattern_cols = [
            col for col in df.columns 
            if ('date' in col.lower() or 'time' in col.lower() or '_at' in col.lower()) 
            and col not in self.date_columns
        ]
        
        if date_pattern_cols:
            self.debug_print(f"Found additional potential date columns: {date_pattern_cols[:5]}...")
            for col in date_pattern_cols:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    continue
                try:
                    # Check if it contains date-like data
                    sample = df[col].dropna().head(5)
                    if len(sample) > 0 and sample.astype(str).str.strip().ne('').any():
                        test_parse = pd.to_datetime(sample, errors='coerce')
                        if test_parse.notna().any():  # At least some valid dates
                            df[col] = pd.to_datetime(df[col], errors='coerce')
                            self.date_columns.append(col)
                            formatted_count += 1
                            self.debug_print(f"  Auto-formatted date column: {col}")
                except:
                    pass  # Not a date column
        
        self.debug_print(f"Date formatting complete. Formatted {formatted_count} columns")
        if failed_columns:
            self.debug_print(f"Failed to format: {failed_columns}")
        
        return df
    
    def extract_payment_terms(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extract PI/CI/BL percentages and BL days from payment terms strings.
        Pure extraction only - no business logic applied.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with extracted payment terms
        """
        self.debug_print("Extracting payment terms...")
        
        if 'supplier_payment_terms' not in df.columns:
            self.debug_print("  No supplier_payment_terms column found, skipping")
            return df
        
        # Extract percentages using multiple regex patterns
        for payment_type, patterns in self.payment_patterns.items():
            col_name = f'{payment_type}_extracted'  # Raw extraction column
            df[col_name] = None
            
            for pattern in patterns:
                # Try each pattern
                extracted = df['supplier_payment_terms'].str.extract(pattern, flags=re.IGNORECASE)[0]
                df[col_name] = df[col_name].fillna(extracted)
            
            # Convert to numeric
            df[col_name] = pd.to_numeric(df[col_name], errors='coerce').fillna(0)
            
            if self.debug:
                non_zero = (df[col_name] > 0).sum()
                self.debug_print(f"  {payment_type}: {non_zero} non-zero values extracted")
        
        # Extract BL Days (just the number, no business rules)
        bl_days_patterns = [
            r'BL\s*(\d+)\s*days?',
            r'BL\s*(\d+)',
            r'(\d+)\s*days?\s*after\s*BL'
        ]
        
        df['BL_Days_extracted'] = None
        for pattern in bl_days_patterns:
            extracted = df['supplier_payment_terms'].str.extract(pattern, flags=re.IGNORECASE)[0]
            df['BL_Days_extracted'] = df['BL_Days_extracted'].fillna(extracted)
        
        df['BL_Days_extracted'] = pd.to_numeric(df['BL_Days_extracted'], errors='coerce').fillna(0)
        
        if self.debug:
            bl_days_count = (df['BL_Days_extracted'] > 0).sum()
            self.debug_print(f"  BL Days: {bl_days_count} values extracted")
        
        return df
    
    def format_numeric_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Convert numeric columns to appropriate numeric types.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with formatted numeric columns
        """
        self.debug_print("Formatting numeric columns...")
        
        formatted_count = 0
        
        for col in self.numeric_columns:
            if col in df.columns:
                try:
                    # Convert to numeric, keeping NaN for non-numeric values
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                    
                    # For integer columns, convert to int where possible
                    if col in self.integer_columns:
                        # Use nullable integer type to handle NaN
                        df[col] = df[col].round().astype('Int64')
                    
                    formatted_count += 1
                    
                    if self.debug:
                        non_null = df[col].notna().sum()
                        self.debug_print(f"  {col}: {non_null} numeric values")
                        
                except Exception as e:
                    self.debug_print(f"  Warning: Could not format {col}: {str(e)}")
        
        # Auto-discover numeric columns by content
        for col in df.columns:
            if col not in self.numeric_columns and col not in self.date_columns:
                # Check if column contains mostly numbers
                try:
                    sample = df[col].dropna().head(100)
                    if len(sample) > 0:
                        # Try converting sample to numeric
                        numeric_sample = pd.to_numeric(sample, errors='coerce')
                        if numeric_sample.notna().sum() > len(sample) * 0.8:  # 80% are numbers
                            df[col] = pd.to_numeric(df[col], errors='coerce')
                            self.numeric_columns.append(col)
                            formatted_count += 1
                            self.debug_print(f"  Auto-formatted numeric column: {col}")
                except:
                    pass
        
        self.debug_print(f"Numeric formatting complete. Formatted {formatted_count} columns")
        
        return df
    
    def validate_composite_keys(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Validate that composite keys are properly formed.
        Recreates them if missing.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with validated composite keys
        """
        self.debug_print("Validating composite keys...")
        
        # Define expected composite keys and their components
        composite_keys = {
            'po_razin': ['document_number', 'item'],
            'po_razin_id': ['document_number', 'item', 'line_id'],
            'razin_mp': ['item', 'marketplace_header'],
            'asin_mp': ['asin', 'marketplace_header'],
            'razin_mp_vendor': ['item', 'marketplace_header', 'Vendor ID']
        }
        
        keys_created = 0
        keys_validated = 0
        
        for key_name, components in composite_keys.items():
            # Check if all component columns exist
            if all(comp in df.columns for comp in components):
                if key_name not in df.columns:
                    # Create the composite key
                    df[key_name] = df[components[0]].astype(str)
                    for comp in components[1:]:
                        df[key_name] = df[key_name] + df[comp].astype(str)
                    keys_created += 1
                    self.debug_print(f"  Created composite key: {key_name}")
                else:
                    keys_validated += 1
                    if self.debug:
                        # Verify key integrity
                        non_empty = (df[key_name] != "").sum()
                        self.debug_print(f"  Validated {key_name}: {non_empty} non-empty values")
            else:
                missing = [c for c in components if c not in df.columns]
                self.debug_print(f"  Cannot create {key_name}, missing: {missing}")
        
        self.debug_print(f"Composite keys: {keys_created} created, {keys_validated} validated")
        
        return df
    
    def clean_string_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Clean and standardize string columns.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with cleaned string columns
        """
        self.debug_print("Cleaning string columns...")
        
        # Columns that should have stripped whitespace
        string_columns_to_clean = [
            'document_number', 'item', 'asin', 'batch_id', 'INB#',
            'po_vendor', 'marketplace_header', 'wh_type',
            'supplier_confirmation_status', 'production_status'
        ]
        
        cleaned_count = 0
        
        for col in string_columns_to_clean:
            if col in df.columns and df[col].dtype == 'object':
                # Strip whitespace
                df[col] = df[col].astype(str).str.strip()
                # Replace multiple spaces with single space
                df[col] = df[col].str.replace(r'\s+', ' ', regex=True)
                cleaned_count += 1
        
        self.debug_print(f"String cleaning complete. Cleaned {cleaned_count} columns")
        
        return df


def format_data(df: pd.DataFrame, mappings: Dict = None, debug: bool = False) -> Tuple[pd.DataFrame, Dict]:
    """
    Convenience function to format data without instantiating the class.
    
    Args:
        df (pd.DataFrame): Raw data from data_fetcher
        mappings (Dict): Additional mappings from data_fetcher
        debug (bool): Enable debug mode
        
    Returns:
        Tuple[pd.DataFrame, Dict]: Formatted dataframe and mappings
    """
    formatter = DataFormatter(debug=debug)
    return formatter.format_all_data(df, mappings or {})


if __name__ == "__main__":
    print("Data Formatter Module - Ready for use")
    print("Usage: formatted_df, mappings = format_data(df, mappings, debug=True)")
