# OTIF Calculation Engine

A data pipeline that consolidates purchase order, invoice, payment, compliance, and shipment data from multiple sources to calculate On-Time-In-Full (OTIF) status for supply chain optimization.

## Features

- **Multi-source data ingestion**: Fetches data from Redshift database tables and Excel mapping files
- **Data normalization**: Standardizes and cleanses data across multiple sources
- **Complex status computation**: Calculates OTIF stages based on payment, shipping, compliance, and QC statuses
- **Modular architecture**: Separated concerns for data fetching, formatting, transformation, and status calculation
- **Debug mode**: Built-in logging for pipeline visibility and troubleshooting

## Tech Stack

- **Python 3.7+**
- **pandas**: Data manipulation and aggregation
- **numpy**: Numerical operations
- **psycopg2**: Redshift database connectivity

## Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/your-org/otif-calculation-engine.git
   cd otif-calculation-engine
   ```

2. **Create a virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install pandas numpy psycopg2-binary
   ```

4. **Configure database credentials**:
   Set environment variables for Redshift connection or update your data ingestion layer.

## Usage

```python
from main import main
from src.data_fetcher import fetch_data_from_redshift

# Load data from Redshift and Excel files
dfs_tables = {
    'po_data': po_df,
    'batch_data': batch_df,
    # ... other required tables
}

dfs_excels = {
    'status_mapping': status_mapping_df,
    'payment_terms_mapping': payment_terms_df,
    # ... other required mappings
}

# Calculate OTIF statuses
result_df = main(dfs_tables=dfs_tables, dfs_excels=dfs_excels, debug=True)
```

## Pipeline Stages

1. **Data Fetching**: Consolidates data from multiple database tables and mappings
2. **Data Formatting**: Standardizes column names, data types, and missing values
3. **Data Transformation**: Applies business logic to derive intermediate fields (payment status, shipping status, compliance checks)
4. **Status Computation**: Evaluates complex rules to compute final OTIF stage

## Project Structure

```
├── main.py                    # Entry point orchestrating the pipeline
├── src/
│   ├── data_fetcher.py       # Data extraction and consolidation
│   ├── data_formatter.py     # Data standardization
│   ├── data_transformers.py  # Business logic transformations
│   ├── status_computation.py # OTIF status calculation
│   └── utils/
│       └── expression_evaluator.py  # Dynamic expression evaluation for rules
├── configs/
│   └── status_rules.json     # OTIF status calculation rules
└── Testing Setup/            # Sample data and test scripts
```

## License

Internal use only.