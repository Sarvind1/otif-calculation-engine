"""
Status Computation Engine for OTIF Stage Calculation
===================================================

Simple rule-based status computation using JSON configuration and expression evaluator.
All complex logic is delegated to the expression evaluator.
"""

import json
import pandas as pd
from typing import Dict
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
try:
    from .utils.expression_evaluator import ExpressionEvaluator
except ImportError:
    # Fallback for direct imports
    from src.utils.expression_evaluator import ExpressionEvaluator


class StatusComputer:
    """
    Simple status computer that delegates all logic to expression evaluator.
    """

    def __init__(self, rules_path: str = None, debug: bool = False):
        self.debug = debug
        self.evaluator = ExpressionEvaluator()

        # Load rules from JSON
        if rules_path is None:
            rules_path = "/Users/teq-admin/Downloads/otif_engine/status_rules.json"

        with open(rules_path, 'r') as f:
            self.rules = json.load(f)

        # Pass derived field mappings to evaluator (for expressions)
        if 'derived_fields' in self.rules:
            self.evaluator.derived_field_mappings = self.rules['derived_fields']

        # Pass field_mappings separately (for variable name mapping only)
        if 'field_mappings' in self.rules:
            self.evaluator.field_mappings = self.rules['field_mappings']
            if debug:
                print(f"[DEBUG] Loaded {len(self.rules['field_mappings'])} field mappings")
                if hasattr(self.evaluator, 'derived_field_mappings'):
                    print(f"[DEBUG] Total derived field expressions: {len(self.evaluator.derived_field_mappings)}")
                print(f"[DEBUG] Sample mappings: shipment_number={self.evaluator.field_mappings.get('shipment_number')}")
                print(f"[DEBUG] Sample mappings: batch_id={self.evaluator.field_mappings.get('batch_id')}")

        self.debug_print("Status computation engine initialized")

    def debug_print(self, message: str):
        """Print debug messages if debug mode is enabled."""
        if self.debug:
            print(f"[StatusComputer] {message}")

    def compute_all_statuses(self, df: pd.DataFrame, mappings: Dict) -> pd.DataFrame:
        """
        Main entry point for status computation using JSON rules.
        All computations are delegated to expression evaluator.
        """
        self.debug_print("Starting rule-based status computation...")

        # Store mappings for status mapping variables
        self.mappings = mappings

        # Setup efficient status mapping lookup
        df = self.setup_status_mapping_lookup(df)

        # Pre-compute lookup columns before expression evaluation
        df = self.add_lookup_columns(df, mappings)

        # Compute all rule categories
        df = self.compute_rule_category(df, 'pending_status_rules', default_value="No")
        df = self.compute_current_status(df)
        df = self.compute_rule_category(df, 'sub_status_rules', default_value="NA")
        df = self.compute_rule_category(df, 'l2_status_rules', default_value="Unknown")
        df = self.compute_rule_category(df, 'responsibility_rules', default_value="Unknown")
        df = self.compute_rule_category(df, 'derived_fields', default_value="")

        self.debug_print("Status computation complete")
        return df

    def setup_status_mapping_lookup(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Setup efficient status mapping lookup instead of creating hundreds of columns.
        """
        status_mapping = self.mappings.get('status_mapping', pd.DataFrame())

        if not status_mapping.empty:
            self.debug_print(f"Status mapping shape: {status_mapping.shape}")

            # Pass the dataframe to evaluator for efficient lookup
            self.evaluator.status_mapping_df = status_mapping

            if self.debug:
                self.debug_print(f"Setup efficient status mapping lookup for {status_mapping.shape[0]} x {status_mapping.shape[1]} table")
        else:
            self.debug_print("No status_mapping found in mappings")
            self.evaluator.status_mapping_df = None

        return df

    def add_lookup_columns(self, df: pd.DataFrame, mappings: Dict) -> pd.DataFrame:
        """
        Pre-compute lookup columns from CSV files to avoid function calls in expressions.
        """
        self.debug_print("Adding lookup columns...")

        try:
            # Load status mapping CSV
            status_mapping_path = "/Users/teq-admin/Downloads/otif_engine/Testing Setup/local_data_dnd/excels/status_mapping.csv"
            status_mapping_df = pd.read_csv(status_mapping_path)

            self.debug_print(f"Loaded status mapping: {status_mapping_df.shape[0]} rows")

            # Create lookup dictionaries for each column we need
            status_to_reporting = dict(zip(status_mapping_df['Status'], status_mapping_df['Reporting Status']))
            status_to_accountable = dict(zip(status_mapping_df['Status'], status_mapping_df['Accountable']))
            status_to_responsible = dict(zip(status_mapping_df['Status'], status_mapping_df['Responsible']))
            status_to_number = dict(zip(status_mapping_df['Status'], status_mapping_df['Status#']))

            # Add lookup columns to dataframe
            df['Reporting_Status_Lookup'] = df.get('Current Status', '').map(status_to_reporting).fillna('')
            df['Accountable_Lookup'] = df.get('Current Status', '').map(status_to_accountable).fillna('')
            df['Responsible_Lookup'] = df.get('Current Status', '').map(status_to_responsible).fillna('')
            df['Status_Number_Lookup'] = df.get('Current Status', '').map(status_to_number).fillna('')

            self.debug_print("Added lookup columns: Reporting_Status_Lookup, Accountable_Lookup, Responsible_Lookup, Status_Number_Lookup")

        except Exception as e:
            self.debug_print(f"Warning: Could not load status mapping CSV: {e}")
            # Add empty columns as fallback
            df['Reporting_Status_Lookup'] = ''
            df['Accountable_Lookup'] = ''
            df['Responsible_Lookup'] = ''
            df['Status_Number_Lookup'] = ''

        return df

    def compute_rule_category(self, df: pd.DataFrame, rule_category: str, default_value: str) -> pd.DataFrame:
        """
        Generic method to compute any rule category by delegating to expression evaluator.
        """
        self.debug_print(f"Computing {rule_category}...")

        rules = self.rules.get(rule_category, {})

        for field_name, rule_expression in rules.items():
            self.debug_print(f"  Evaluating: {field_name}")
            if self.debug and field_name == 'L2 Final Status':
                self.debug_print(f"    Rule expression: {rule_expression[:100]}...")

            # Initialize column with default
            df[field_name] = default_value

            # Evaluate rule for each row using appropriate evaluator
            for idx, row in df.iterrows():
                try:
                    # For pending status rules, use the new status rule evaluator
                    if rule_category == 'pending_status_rules':
                        result = self.evaluator.evaluate_status_rule(rule_expression, row)
                        # Convert boolean result to Yes/No for pending statuses
                        if isinstance(result, bool):
                            df.at[idx, field_name] = "Yes" if result else "No"
                        else:
                            df.at[idx, field_name] = str(result) if result is not None else default_value
                    elif rule_category in ['sub_status_rules', 'l2_status_rules', 'responsibility_rules']:
                        # Use status rule evaluator for rule categories that need field mappings
                        result = self.evaluator.evaluate_status_rule(rule_expression, row)
                        df.at[idx, field_name] = str(result) if result is not None else default_value
                    else:
                        # Use status rule evaluator for derived fields too (handles field mappings better)
                        result = self.evaluator.evaluate_status_rule(rule_expression, row)
                        df.at[idx, field_name] = str(result) if result is not None else default_value

                except Exception as e:
                    if self.debug:
                        self.debug_print(f"    Error evaluating {field_name} for row {idx}: {e}")
                    df.at[idx, field_name] = default_value

        return df

    def compute_current_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Determine current status based on pending status hierarchy.
        Simple iteration through hierarchy - no complex logic.
        """
        self.debug_print("Computing current status using hierarchy...")

        status_hierarchy = self.rules.get('status_hierarchy', [])

        def get_current_status(row):
            for status in status_hierarchy:
                if row.get(status, "No") == "Yes":
                    return status
            return None

        df['Current Status'] = df.apply(get_current_status, axis=1)
        df['Status #'] = df['Current Status'].str.extract(r'^([^\.]+)').fillna('')

        return df


def compute_statuses(df: pd.DataFrame, mappings: Dict = None, rules_path: str = None, debug: bool = False) -> pd.DataFrame:
    """
    Convenience function to compute statuses using JSON rules.

    Args:
        df (pd.DataFrame): Transformed data from data_transformers
        mappings (Dict): Additional mappings needed
        rules_path (str): Path to status rules JSON file
        debug (bool): Enable debug mode

    Returns:
        pd.DataFrame: Dataframe with computed statuses
    """
    computer = StatusComputer(rules_path=rules_path, debug=debug)
    return computer.compute_all_statuses(df, mappings or {})


if __name__ == "__main__":
    print("Rule-based Status Computation Engine - Ready for use")
    print("Usage: result_df = compute_statuses(transformed_df, mappings, rules_path, debug=True)")