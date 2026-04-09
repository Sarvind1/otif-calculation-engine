# Project Brain - OTIF Stage Calculation Engine

**Author**: Sarvind

## Project Overview
OTIF (On Time In Full) stage calculation engine for tracking and managing purchase order lifecycle stages. The system processes multiple data sources to calculate current status, sub-status, and responsibility assignments for each PO line.

## Current File Structure
```
otif_engine/
├── project_brain.md          # Project documentation and knowledge base
├── development_practices.md  # Development guidelines and best practices
├── project_plan.csv          # Project status on module-feature level
├── main.py                   # Main entry point
├── src/
│   ├── data_fetcher.py      # Extract relevant datapoints from dataframes
│   ├── data_formatter.py    # Format data into primary datapoints
│   ├── data_transformers.py # Transform primary data to derived datapoints
│   ├── status_computation.py # Calculate status using JSON rules
│   └── utils/
│       └── expression_evaluator.py # Dynamic expression evaluation
├── configs/
│   └── status_rules.json    # Business logic configuration
└── Testing Setup/            # Testing related files and data
    ├── consolidated_data.csv # Consolidated test data
    ├── creds.txt            # Credentials file
    ├── imports.py           # Import statements and dependencies
    ├── ingestion_excels.py  # Excel data ingestion script
    ├── ingestion_tables_multithreading.py # Multi-threaded table ingestion
    ├── sharepoint.py        # SharePoint integration utilities
    ├── testing_main.ipynb   # End-to-end testing notebook for all modules
    └── local_data_dnd/      # Local data directory (do not disturb)
```

## Architecture Components

### 1. Data Fetching Module
**Purpose**: Extract and consolidate all data sources into a single unified dataframe
- **Input Sources**:
  - Database tables (via `dfs_tables`)
  - Excel files (via `dfs_excels`)
- **Key Tables**:
  - `po_data`: Core purchase order information (base dataframe)
  - `pl_data`: Packing list data
  - `batch_data`: Batch-level information
  - `inb_data`: Inbound shipment data
  - Various support tables for compliance, payments, etc.
- **Implementation**:
  - Single module: `data_fetcher.py`
  - Entry point: `fetch_all_data(dfs_tables, dfs_excels, debug=False)`
  - Pure extraction and mapping - no business logic
  - Returns consolidated dataframe with all mapped columns
  - Debug mode for tracing data flow

### 2. Data Formatting Layer
**Purpose**: Standardize and clean data without applying business logic
- **Implementation**: `data_formatter.py`
- **Key Functions**:
  - Date standardization (string → datetime objects)
  - Null value standardization (NA/None/null → "")
  - Payment terms extraction (regex parsing)
  - Numeric type conversion
  - String cleaning and trimming
- **Primary Datapoints**: 
  - Date fields: All columns with 'date', 'time', or '_at' patterns
  - Payment extractions: PI_extracted, CI_extracted, BL_extracted, BL_Days_extracted
  - Composite keys: Validated but created in data_fetcher

### 3. Data Transformers
**Purpose**: Apply business logic and calculate derived fields
- **Implementation**: `data_transformers.py`
- **Key Transformations**:
  - **Basic Calculations**: Pending Units/Value
  - **Payment Logic**: 
    - BL Days >= 45 rule
    - Line/Batch/INB Payment Types (most restrictive wins)
  - **Status Calculations**:
    - Invoice Submission Status (line/batch/INB levels)
    - Payment Status and Approval Status
    - QC Pending (batch aggregation)
    - Batch Pickup Status (complex date logic)
    - Shipping Status
    - Telex Status (multiple sources)
  - **Date Calculations**:
    - PRD Delay Decision
    - Estimated OTIF Delivery Date (waterfall logic)
  - **Groupings**: 
    - Marketplace grouping (LATAM)
    - Batch Compliance (all approved or pending)

### 4. Status Computation Engine
**Configuration-Driven Logic**: JSON-based rules for status determination
- **Pending Status Columns**: 31 distinct checkpoint statuses (A-D prefixes for blockers, 01-31 for process stages)
- **Current Status**: First "Yes" value in the pending columns sequence
- **Sub-Status**: Detailed breakdown with specific conditions
- **Responsibility Assignment**: Maps to accountable teams/individuals

## Key Business Logic Patterns

### 1. Waterfall Logic
Used extensively for date calculations and status determinations:
```python
def waterfall_calculation(row):
    if condition1:
        return value1
    elif condition2:
        return value2
    else:
        return default_value
```

### 2. Batch Aggregation
Many statuses aggregate at batch level (most restrictive wins):
```python
def batch_aggregation(row, po_data, field):
    filtered = po_data[po_data['batch_id'] == row['batch_id']][field]
    if (filtered == 'Restrictive Value').any():
        return 'Restrictive Value'
    else:
        return row[field]
```

### 3. Conditional Mapping
Status mappings based on multiple conditions:
```python
status = map_value if condition else alternative_map[key]
```

## Critical Data Dependencies

### 1. Batch ID
- Central grouping mechanism
- Drives aggregated calculations
- Missing batch_id defaults to line-level logic

### 2. INB# (Inbound Number)
- Links to shipment tracking
- Triggers shipping/delivery statuses
- Required for telex release logic

### 3. Payment Terms
- PI/CI/BL percentages drive payment flow
- BL Days special handling for deferred payments
- Invoice submission gates payment approval

## Status Flow Hierarchy

1. **Pre-Production**: PO approval → Supplier confirmation → PI handling
2. **Production**: PRD setting → Under production → Ready for batching
3. **Pre-Shipment**: Batch creation → QC → Booking → Pickup
4. **In-Transit**: INB creation → Shipping → Telex release
5. **Delivery**: Stock receiving → PO closing

## Expression Evaluator Integration
The `expression_evaluator.py` module enables:
- Dynamic date calculations: `max(date1, date2)`, `add_days(date, 5)`
- Conditional logic: `cond(status == 'Approved', date1, date2)`
- Stage references: `stage_01 + 5` (references to calculated values)

## Performance Considerations

### 1. DataFrame Operations
- Avoid iterative lookups in apply functions
- Pre-compute mapping dictionaries
- Use vectorized operations where possible

### 2. Memory Management
- Process data in chunks for large datasets
- Clear intermediate dataframes
- Use appropriate data types (int vs float, category for strings)

### 3. Debugging Strategy
- Implement debug mode flags
- Add strategic print statements
- Log calculation steps for complex logic

## Common Pitfalls & Solutions

### 1. Date Handling
- **Issue**: Mixed date formats, timezone issues
- **Solution**: Standardize to datetime objects early, handle timezones explicitly

### 2. Missing Data
- **Issue**: NaN, empty strings, "NA" values
- **Solution**: Consistent null checking, use fillna strategically

### 3. Circular Dependencies
- **Issue**: Status A depends on Status B which depends on Status A
- **Solution**: Clear hierarchy, break circular refs with intermediate calculations

## Future Enhancement Opportunities

1. **Configuration Management**:
   - Move all business rules to JSON configs
   - Version control for rule changes
   - A/B testing for rule modifications

2. **Performance Optimization**:
   - Parallel processing for independent calculations
   - Caching for expensive lookups
   - Database query optimization

3. **Monitoring & Alerting**:
   - Track calculation performance
   - Alert on data quality issues
   - Dashboard for status distribution

## Testing Strategy

### 1. Unit Tests
- Individual transformer functions
- Expression evaluator edge cases
- Date calculation scenarios

### 2. Integration Tests
- Full pipeline testing via `testing_main.ipynb`
- Tests data flow through all three modules
- Validates key transformations
- Batch aggregation logic verification

### 3. Data Quality Tests
- Required field validation
- Referential integrity checks
- Business rule compliance

### 4. End-to-End Testing
**Location**: `/Testing Setup/testing_main.ipynb`

**Features**:
- Complete pipeline testing (Fetcher → Formatter → Transformer)
- Debug and production mode performance comparison
- Data quality validation
- Business logic verification
- Scenario-based testing
- Performance metrics and benchmarking

**Test Sections**:
1. **Setup**: Load data from local files or SharePoint
2. **Pipeline Execution**: Run all modules with timing
3. **Data Analysis**: Verify critical fields and transformations
4. **Quality Checks**: Validate data integrity and consistency
5. **Business Logic**: Test specific scenarios and rules
6. **Performance**: Compare debug vs production speeds
7. **Export**: Save results for further analysis

## Implementation Status (as of latest update)

### ✅ Completed Modules:
1. **data_fetcher.py**: Fully implemented with all mappings
2. **data_formatter.py**: Complete with adaptive formatting
3. **data_transformers.py**: All business logic implemented
4. **testing_main.ipynb**: Comprehensive end-to-end testing notebook

### 🔄 Next Steps:
1. **status_computation.py**: Implement JSON-driven status calculation
2. **configs/status_rules.json**: Define business rules configuration
3. **main.py**: Orchestrate full pipeline
4. **Performance optimization**: Add caching and parallel processing