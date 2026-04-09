"""
OTIF Stage Calculation Engine - Main Pipeline
============================================

Main orchestration pipeline that replicates old_main.py logic efficiently.
Coordinates data fetching, formatting, transformation, and status computation.
"""

import sys
import time
from pathlib import Path

# Add src to Python path
sys.path.append(str(Path(__file__).parent / "src"))

from src.data_fetcher import fetch_all_data
from src.data_formatter import format_data
from src.data_transformers import transform_data
from src.status_computation import compute_statuses


def main(dfs_tables=None, dfs_excels=None, debug=False):
    """
    Main entry point for OTIF stage calculation engine.
    Replicates old_main.py functionality with clean architecture.

    Args:
        dfs_tables (dict): Dictionary containing database table dataframes
        dfs_excels (dict): Dictionary containing excel file dataframes
        debug (bool): Enable debug mode for detailed logging

    Returns:
        pd.DataFrame: Final dataframe with all OTIF status calculations
    """

    if debug:
        print("\n" + "="*60)
        print("OTIF STAGE CALCULATION ENGINE")
        print("="*60)

    start_time = time.time()

    # Validate inputs
    if dfs_tables is None or dfs_excels is None:
        if debug:
            print("[ERROR] Missing required inputs: dfs_tables and dfs_excels")
        raise ValueError("Both dfs_tables and dfs_excels are required")

    try:
        # Stage 1: Data Fetching and Mapping
        if debug:
            print("\n[STAGE 1] Data Fetching and Mapping...")
            print("-" * 40)

        fetched_df, mappings = fetch_all_data(dfs_tables, dfs_excels, debug=debug)

        if debug:
            print(f"✓ Data fetched: {fetched_df.shape[0]} rows, {fetched_df.shape[1]} columns")
            stage1_time = time.time()
            print(f"  Time: {stage1_time - start_time:.2f}s")

        # Stage 2: Data Formatting and Standardization
        if debug:
            print("\n[STAGE 2] Data Formatting and Standardization...")
            print("-" * 40)

        formatted_df, updated_mappings = format_data(fetched_df, mappings, debug=debug)

        if debug:
            print(f"✓ Data formatted: {formatted_df.shape[0]} rows, {formatted_df.shape[1]} columns")
            stage2_time = time.time()
            print(f"  Time: {stage2_time - stage1_time:.2f}s")

        # Stage 3: Data Transformation and Business Logic
        if debug:
            print("\n[STAGE 3] Data Transformation and Business Logic...")
            print("-" * 40)

        transformed_df = transform_data(formatted_df, updated_mappings, debug=debug)

        if debug:
            print(f"✓ Data transformed: {transformed_df.shape[0]} rows, {transformed_df.shape[1]} columns")
            stage3_time = time.time()
            print(f"  Time: {stage3_time - stage2_time:.2f}s")

        # Stage 4: Status Computation using Rules Engine
        if debug:
            print("\n[STAGE 4] Status Computation using Rules Engine...")
            print("-" * 40)

        final_df = compute_statuses(transformed_df, updated_mappings, debug=debug)

        if debug:
            print(f"✓ Status computation complete: {final_df.shape[0]} rows, {final_df.shape[1]} columns")
            stage4_time = time.time()
            print(f"  Time: {stage4_time - stage3_time:.2f}s")

        # Pipeline Summary
        total_time = time.time() - start_time
        if debug:
            print("\n" + "="*60)
            print("PIPELINE SUMMARY")
            print("="*60)
            print(f"✓ Total processing time: {total_time:.2f}s")
            print(f"✓ Final output: {final_df.shape[0]} rows × {final_df.shape[1]} columns")

            # Show sample of key status columns
            status_columns = [col for col in final_df.columns if 'Status' in col or 'Pending' in col]
            if status_columns:
                print(f"✓ Status columns created: {len(status_columns)}")
                if debug and len(status_columns) > 0:
                    print(f"  Sample: {status_columns[:5]}...")

            print("✓ OTIF calculation pipeline completed successfully!")
            print("="*60)

        return final_df

    except Exception as e:
        if debug:
            print(f"\n[ERROR] Pipeline failed: {str(e)}")
            import traceback
            traceback.print_exc()
        raise


def run_test_pipeline():
    """
    Test function to run pipeline with sample data.
    """
    print("OTIF Engine Test Mode")
    print("Note: This requires actual data files to run")

    # Placeholder for test data - would need actual data files
    sample_dfs_tables = {
        'po_data': None,  # Would load from actual data source
        'pl_data': None,
        'batch_data': None,
        'inb_data': None,
        'telex_tableau': None,
        'pi_data': None,
        'pi_ns_data': None,
        'supplier_confirmation': None,
        'master_data': None,
        'compliance_hubspot': None,
        'hs_codes_data': None
    }

    sample_dfs_excels = {
        'memo_mapping': None,  # Would load from actual Excel files
        'status_mapping': None,
        'blockers_mapping': None,
        # ... etc
    }

    print("Test mode requires actual data files to be loaded.")
    print("Please call main(dfs_tables, dfs_excels, debug=True) with real data.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        run_test_pipeline()
    else:
        print("OTIF Stage Calculation Engine")
        print("Usage:")
        print("  import main")
        print("  result = main.main(dfs_tables, dfs_excels, debug=True)")
        print("  ")
        print("Or for test mode:")
        print("  python main.py --test")
