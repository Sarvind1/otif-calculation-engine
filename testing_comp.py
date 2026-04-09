# Compare specific ID: 35398685 between old and new methods
import pandas as pd
import sys
import os
from pathlib import Path

# Add src to Python path
sys.path.append(str(Path(__file__).parent / "src"))
sys.path.append(str(Path(__file__).parent / "Old Structure"))

def load_test_data():
    """Load test data from local files"""
    print("Loading test data...")

    # Load tables
    csv_folder = "./Testing Setup/local_data_dnd/tables/"
    csv_files = [f for f in os.listdir(csv_folder) if f.endswith(".csv")]
    dfs_tables = {}

    for file in csv_files:
        name = file.replace(".csv", "")
        file_path = os.path.join(csv_folder, file)
        try:
            df = pd.read_csv(file_path, encoding='utf-8')
        except UnicodeDecodeError:
            df = pd.read_csv(file_path, encoding='latin1')
        dfs_tables[name] = df

    # Load excels
    csv_folder = "./Testing Setup/local_data_dnd/excels"
    csv_files = [f for f in os.listdir(csv_folder) if f.endswith(".csv")]
    dfs_excels = {}

    for file in csv_files:
        name = file.replace(".csv", "")
        file_path = os.path.join(csv_folder, file)
        try:
            df = pd.read_csv(file_path, encoding='utf-8')
        except UnicodeDecodeError:
            df = pd.read_csv(file_path, encoding='latin1')
        dfs_excels[name] = df

    print(f"Loaded {len(dfs_tables)} tables and {len(dfs_excels)} excel files")
    return dfs_tables, dfs_excels

def compare_id_output(target_id, dfs_tables, dfs_excels):
    """Compare output for specific ID between old and new methods"""

    print(f"Comparing ID {target_id} between old and new methods:")
    print("="*60)

    try:
        # Import modules
        from src.data_fetcher import fetch_all_data
        from src.data_formatter import format_data
        from src.data_transformers import transform_data
        from src.status_computation import compute_statuses
        import old_main

        # Run new method
        print("Running new method...")
        fetched_df, mappings = fetch_all_data(dfs_tables, dfs_excels, debug=False)
        formatted_df, updated_mappings = format_data(fetched_df, mappings, debug=False)
        transformed_df = transform_data(formatted_df, updated_mappings, debug=False)
        new_df = compute_statuses(transformed_df, updated_mappings, debug=False)

        # Run old method
        print("Running old method...")
        old_df = old_main.main(dfs_tables, dfs_excels)

        # Filter for target ID
        new_row = new_df[new_df['id'] == target_id].copy()
        old_row = old_df[old_df['id'] == target_id].copy()

        if len(new_row) == 0:
            print(f"❌ ID {target_id} not found in new method output")
            return
        elif len(old_row) == 0:
            print(f"❌ ID {target_id} not found in old method output")
            return
        else:
            print(f"✅ Found ID {target_id} in both outputs")

        # Compare key status fields
        key_fields = ['Current Status', 'Final Responsibility', 'L2 Final Status', 'Sub Status']

        print(f"\n📊 STATUS COMPARISON:")
        print("-" * 40)

        for field in key_fields:
            new_val = new_row[field].iloc[0] if field in new_row.columns else "N/A"
            old_val = old_row[field].iloc[0] if field in old_row.columns else "N/A"

            match = "✅" if str(new_val) == str(old_val) else "❌"
            print(f"{field}:")
            print(f"  New: {new_val}")
            print(f"  Old: {old_val}")
            print(f"  {match} {'Match' if match == '✅' else 'Different'}")
            print()

        # Show pending status comparison for differences
        pending_cols = [col for col in new_row.columns if 'Pending' in col and col.endswith('Pending')]
        if pending_cols:
            print(f"📊 PENDING STATUS DIFFERENCES:")
            print("-" * 40)
            differences_found = False
            for col in pending_cols:
                new_val = new_row[col].iloc[0] if col in new_row.columns else "N/A"
                old_val = old_row[col].iloc[0] if col in old_row.columns else "N/A"
                if str(new_val) != str(old_val):
                    print(f"{col}: New={new_val}, Old={old_val}")
                    differences_found = True

            if not differences_found:
                print("No differences in pending statuses")

        # Save individual comparison
        new_row.to_csv(f'new_method_id_{target_id}.csv', index=False)
        old_row.to_csv(f'old_method_id_{target_id}.csv', index=False)
        print(f"\n💾 Individual outputs saved for ID {target_id}")

    except Exception as e:
        print(f"Error during comparison: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    target_id = 35398685
    print(f"Testing comparison for ID: {target_id}")

    # Load data and run comparison
    dfs_tables, dfs_excels = load_test_data()
    compare_id_output(target_id, dfs_tables, dfs_excels)