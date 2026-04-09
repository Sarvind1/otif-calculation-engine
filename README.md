# OTIF Stage Calculation Engine

A high-performance data pipeline for calculating On-Time In-Full (OTIF) status across supply chain operations. Ingests purchase orders, shipments, payment data, and compliance information from multiple sources, applies complex business logic, and outputs comprehensive delivery and status metrics.

## Features

- **Multi-source Data Integration**: Consolidates data from Redshift database tables and Excel mapping files
- **Modular Pipeline Architecture**: Separated concerns for fetching, formatting, transforming, and computing statuses
- **Complex Status Calculations**: Evaluates payment status, shipping status, compliance status, QC checks, and delivery timeliness
- **Dynamic Rule Engine**: Expression evaluator with custom functions for flexible TAT calculations and status determination
- **Debug Mode**: Detailed logging and performance tracking at each pipeline stage
- **Efficient Data Processing**: Handles large datasets with optimized DataFrame operations

## Tech Stack

- **Python 3.7+**
- **pandas**: Data manipulation and analysis
- **NumPy**: Numerical operations
- **redshift-connector**: Redshift database integration

## Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/your-org/otif-engine.git
   cd otif-engine
   ```

2. Create a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install pandas numpy redshift-connector
   ```

4. Configure your database credentials in the appropriate config files (see `Testing Setup/ingestion_tables_multithreading.py` for connection parameters).

## Usage

```python
from src.data_fetcher import fetch_all_data
from src.data_formatter import format_data
from src.data_transformers import transform_data
from src.status_computation import compute_statuses
from main import main

# Run the complete OTIF pipeline
result_df = main(dfs_tables=tables_dict, dfs_excels=excels_dict, debug=True)
```

The pipeline processes data through four stages:
1. **Data Fetching**: Consolidates tables and Excel mappings
2. **Data Formatting**: Standardizes column names and data types
3. **Data Transformation**: Applies business logic for payment, QC, shipping, compliance
4. **Status Computation**: Evaluates dynamic expressions and computes final OTIF status

## Project Structure

- `main.py` - Main orchestration pipeline
- `src/` - Core pipeline modules
  - `data_fetcher.py` - Data extraction and consolidation
  - `data_formatter.py` - Data standardization
  - `data_transformers.py` - Business logic and calculations
  - `status_computation.py` - Status determination engine
  - `utils/expression_evaluator.py` - Dynamic expression evaluation
- `Testing Setup/` - Data ingestion scripts and sample test data
- `configs/` - Configuration files (status rules, mappings)

## Development

For development practices and architectural decisions, see `development_practices.md` and `project_brain.md`.