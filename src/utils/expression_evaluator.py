"""
Expression Evaluation Engine
============================

Dynamic expression evaluation with custom functions for TAT calculations and status rules.
"""

import ast
from datetime import datetime, timedelta
from typing import Any, Optional, Tuple, Dict
import pandas as pd
import numpy as np


class ExpressionEvaluator:
    """
    Evaluates dynamic expressions with custom functions.
    
    Supported functions:
    - max(date1, date2, ...): Returns latest datetime
    - add_days(date, days): Adds days to a date
    - cond(condition, true_val, false_val): Conditional evaluation
    """
    
    def __init__(self):
        self.calculated_adjustments = {}
        self.status_mapping_df = None  # Will be set by StatusComputer

        # Field name mapping for status rules (handles column names with spaces)
        self.field_mapping = {
            'Batch_Pickup_Status': 'Batch Pickup Status',
            'Supplier_Confirmation_VP_Check': 'Supplier Confirmation VP Check',
            'VP_PI_Status': 'VP PI Status',
            'PI_Payment_Status': 'PI Payment Status',
            'Line_Payment_Type': 'Line Payment Type',
            'Packaging_Status': 'Packaging Status',
            'Transparency_Check': 'Transparency Check',
            'Transparency_Pending': 'Transparency Pending',
            'PRD_Delay_Decision': 'PRD Delay Decision',
            'Batch_Payment_Type': 'Batch Payment Type',
            'Batch_Payment_Status': 'Batch Payment Status',
            'Compliance_Status': 'Compliance Status',
            'MD_Blocker': 'MD Blocker',
            'Current_Status': 'Current Status',
            'Batch_Sign_Off': 'Batch Sign-Off',
            'Batch_Payment_Approval_Status': 'Batch Payment Approval Status',
            'Max_QC_Date': 'Max QC Date',
            'Batch_QC_Pending': 'Batch QC Pending',
            'Actual_pick_up_date': 'Actual pick-up date',
            'Gate_In_Date': 'Gate In Date',
            'Shipping_Status': 'Shipping Status',
            'Actual_Delivery_Date': 'Actual Delivery Date',
            # Additional mappings for actual columns
            'considered_for_anti_po': 'considered_for_anti_po',
            'final_status': 'final_status',
            'supplier_confirmation_status': 'supplier_confirmation_status',
            'prd': 'prd',
            'batch_id': 'batch_id',
            'wh_type': 'wh_type',
            'prd_reconfirmation': 'prd_reconfirmation',
        }
    
    def set_calculated_adjustments(self, adjustments):
        """Set the calculated adjustments cache for stage references"""
        self.calculated_adjustments = adjustments
    
    def get_date_value(self, field_name: str, po_row: pd.Series) -> Optional[datetime]:
        if field_name not in po_row.index:
            print(f"[warn] Field '{field_name}' not found in PO data")
            return None
        
        value = po_row[field_name]
        
        if pd.isna(value) or value == "" or value == "NA":
            return None
        
        if isinstance(value, datetime):
            return value
        
        if isinstance(value, str):
            try:
                for fmt in ["%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%d/%m/%Y"]:
                    try:
                        return datetime.strptime(value, fmt)
                    except ValueError:
                        continue
                return pd.to_datetime(value)
            except:
                print(f"[warn] Could not parse date from field '{field_name}': {value}")
                return None
        
        return None
    
    def evaluate_expression(self, expression: str, po_row: pd.Series) -> Tuple[Optional[datetime], str]:
        try:
            # Debug: Check for problematic expressions
            if any(word in expression for word in ['Telex', 'Action', 'Status']) and ' ' in expression:
                print(f"[DEBUG] Evaluating regular expression with spaces: {expression}")
                print(f"[DEBUG] This might be a column name being evaluated as expression")

            tree = ast.parse(expression, mode='eval')
            result = self._eval_node(tree.body, po_row)

            if isinstance(result, datetime):
                return result, f"Calculation: {expression} = {result.strftime('%Y-%m-%d %H:%M:%S')}"
            elif result is not None:
                return result, f"Calculation: {expression} = {result}"
            else:
                return None, f"Calculation failed: {expression}"
        except Exception as e:
            print(f"[error] Error evaluating expression '{expression}': {e}")
            return None, f"Calculation error: {expression} ({str(e)})"

    def _status_lookup(self, row, col):
        """Efficient status mapping lookup function."""
        try:
            if hasattr(self, 'status_mapping_df') and self.status_mapping_df is not None:
                if 0 <= row < len(self.status_mapping_df) and 0 <= col < len(self.status_mapping_df.columns):
                    return str(self.status_mapping_df.iloc[row, col])
            return ""
        except:
            return ""

    def _eval_node(self, node: ast.AST, po_row: pd.Series) -> Any:
        if isinstance(node, ast.Name):
            var_name = node.id
            if var_name.startswith('stage_'):
                stage_id = var_name.replace('stage_', '')
                value = self.calculated_adjustments.get(stage_id, (None, {}))[0]
                print(f"[eval] stage variable '{var_name}' -> {value}")
                return value
            else:
                # Check derived field mappings first (e.g., Current_Status -> "Current Status")
                actual_field_name = var_name
                if hasattr(self, 'field_mappings') and var_name in self.field_mappings:
                    actual_field_name = self.field_mappings[var_name]
                    print(f"[eval] mapped field '{var_name}' -> '{actual_field_name}'")

                # Use get_date_value first
                value = self.get_date_value(actual_field_name, po_row)
                if value is not None:
                    print(f"[eval] field variable '{var_name}' -> {value} (parsed as date)")
                    return value

                # fallback to raw value
                value = po_row.get(actual_field_name)
                print(f"[eval] field variable '{var_name}' -> {value} (raw fallback)")
                return value
        
        elif isinstance(node, ast.Constant):
            print(f"[eval] constant -> {node.value}")
            return node.value
        
        elif isinstance(node, ast.List):
            elements = [self._eval_node(elt, po_row) for elt in node.elts]
            print(f"[eval] list -> {elements}")
            return elements
        
        elif isinstance(node, ast.UnaryOp):
            operand = self._eval_node(node.operand, po_row)
            if isinstance(node.op, ast.USub):
                print(f"[eval] unary -{operand}")
                return -operand
            elif isinstance(node.op, ast.UAdd):
                print(f"[eval] unary +{operand}")
                return +operand
            else:
                raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        
        elif isinstance(node, ast.BinOp):
            left = self._eval_node(node.left, po_row)
            right = self._eval_node(node.right, po_row)
            print(f"[eval] binary op {type(node.op).__name__} between {left} and {right}")
            
            if left is None or right is None:
                return None
            
            if isinstance(node.op, ast.Add):
                if isinstance(left, datetime) and isinstance(right, (int, float)):
                    return left + timedelta(days=right)
                elif isinstance(right, datetime) and isinstance(left, (int, float)):
                    return right + timedelta(days=left)
                else:
                    return left + right
            
            elif isinstance(node.op, ast.Sub):
                if isinstance(left, datetime) and isinstance(right, (int, float)):
                    return left - timedelta(days=right)
                elif isinstance(left, datetime) and isinstance(right, datetime):
                    return (left - right).days
                else:
                    return left - right
            
            elif isinstance(node.op, ast.Mult):
                return left * right
            
            elif isinstance(node.op, ast.Div):
                return left / right if right != 0 else None
            
            else:
                print(f"[warn] Unsupported binary operation: {type(node.op)}")
                return None
        
        elif isinstance(node, ast.Compare):
            left = self._eval_node(node.left, po_row)
            right = self._eval_node(node.comparators[0], po_row)
            op = node.ops[0]

            print(f"[eval] comparison {left} {type(op).__name__} {right}")

            if isinstance(op, ast.Eq):
                return left == right
            elif isinstance(op, ast.NotEq):
                return left != right
            elif isinstance(op, ast.Lt):
                return left < right
            elif isinstance(op, ast.LtE):
                return left <= right
            elif isinstance(op, ast.Gt):
                return left > right
            elif isinstance(op, ast.GtE):
                return left >= right
            elif isinstance(op, ast.In):
                return left in right
            elif isinstance(op, ast.NotIn):
                return left not in right
            else:
                raise ValueError(f"Unsupported comparison operator: {type(op).__name__}")

        elif isinstance(node, ast.BoolOp):
            # Handle boolean operations (and, or)
            if isinstance(node.op, ast.And):
                # For 'and', all values must be truthy
                for value_node in node.values:
                    value = self._eval_node(value_node, po_row)
                    if not value:
                        print(f"[eval] boolean and -> False (short-circuit)")
                        return False
                print(f"[eval] boolean and -> True")
                return True
            elif isinstance(node.op, ast.Or):
                # For 'or', any value can be truthy
                for value_node in node.values:
                    value = self._eval_node(value_node, po_row)
                    if value:
                        print(f"[eval] boolean or -> True (short-circuit)")
                        return True
                print(f"[eval] boolean or -> False")
                return False
            else:
                raise ValueError(f"Unsupported boolean operator: {type(node.op).__name__}")

        
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
                
                if func_name in ['iff', 'cond']:
                    if len(node.args) != 3:
                        raise ValueError("cond/iff requires exactly 3 arguments")
                    # Evaluate only the condition first
                    condition = self._eval_node(node.args[0], po_row)
                    print(f"[eval] function call '{func_name}' with condition {condition}")
                    
                    if condition:
                        # Evaluate and return true branch only
                        true_val = self._eval_node(node.args[1], po_row)
                        print(f"[eval] function call '{func_name}' true branch -> {true_val}")
                        return true_val
                    else:
                        # Evaluate and return false branch only
                        false_val = self._eval_node(node.args[2], po_row)
                        print(f"[eval] function call '{func_name}' false branch -> {false_val}")
                        return false_val
                
                else:
                    # For other functions, evaluate all arguments eagerly
                    args = [self._eval_node(arg, po_row) for arg in node.args]
                    print(f"[eval] function call '{func_name}' with args {args}")
                    
                    if func_name == 'max':
                        # Filter out None values
                        valid_args = [arg for arg in args if arg is not None]
                        try:
                            return max(valid_args) if valid_args else None
                        except Exception as e:
                            print(f"[error] max() failed on args {valid_args}: {e}")
                            return None
                    
                    elif func_name == 'add_days':
                        if len(args) >= 2 and isinstance(args[0], datetime) and isinstance(args[1], (int, float)):
                            return args[0] + timedelta(days=int(args[1]))
                        return None
                    
                    else:
                        raise ValueError(f"Unknown function: {func_name}")

        
        else:
            raise ValueError(f"Unsupported AST node type: {type(node).__name__}")

    def evaluate_status_rule(self, expression: str, row: pd.Series) -> Any:
        """
        Evaluate status rule expressions using safe eval with row context.
        Handles simple Python expressions like 'field in [value1, value2]'.
        """
        try:
            # Create safe context with row data and built-in functions
            context = self._create_safe_context(row)

            # Debug: Check if problematic variables are in context
            if ('shipment_number' in expression or 'batch_id' in expression or 'telex_batch_status' in expression or
                'L2 Final Status' in expression or 'Current_Status' in expression):
                print(f"[DEBUG] Evaluating expression: {expression[:100]}...")
                print(f"[DEBUG] Current_Status in context: {'Current_Status' in context}")
                if 'Current_Status' in context:
                    print(f"[DEBUG] Current_Status value: {context['Current_Status']}")
                print(f"[DEBUG] shipment_number in context: {'shipment_number' in context}")
                print(f"[DEBUG] batch_id in context: {'batch_id' in context}")
                print(f"[DEBUG] telex_batch_status in context: {'telex_batch_status' in context}")
                if hasattr(self, 'field_mappings'):
                    print(f"[DEBUG] Field mappings available: {len(self.field_mappings)} items")
                    print(f"[DEBUG] Current_Status mapping: {self.field_mappings.get('Current_Status')}")
                else:
                    print(f"[DEBUG] No field_mappings available")

            # Check if this is a simple column reference (not a complex expression)
            if expression in row.index:
                # This is a direct column reference, just return the value
                result = row[expression]
            else:
                # This is a complex expression, evaluate it
                result = eval(expression, {"__builtins__": {}}, context)

            return result

        except Exception as e:
            print(f"[error] Error evaluating status rule '{expression}': {e}")
            return False  # Default to False for status rules

    def _create_safe_context(self, row: pd.Series) -> Dict[str, Any]:
        """Create a safe evaluation context with row data and helper functions."""
        context = {}

        # Add row data with field mapping
        for col in row.index:
            # Use original column name
            safe_name = col.replace(' ', '_').replace('-', '_').replace('.', '_').replace('#', '_Number')
            context[safe_name] = row[col]

            # Also add mapped names for rules
            for rule_name, actual_name in self.field_mapping.items():
                if actual_name == col:
                    context[rule_name] = row[col]

        # Add direct column access for unmapped fields
        for col in row.index:
            context[col] = row[col]

        # Add field mappings for variable names (separate from expression evaluation)
        if hasattr(self, 'field_mappings'):
            mapped_count = 0
            for rule_name, actual_name in self.field_mappings.items():
                if actual_name in row.index:
                    context[rule_name] = row[actual_name]
                    mapped_count += 1
                    # Debug specific problematic mappings
                    if rule_name in ['shipment_number', 'batch_id', 'telex_batch_status']:
                        print(f"[DEBUG] Mapped {rule_name} -> {actual_name} = {row[actual_name]}")
            print(f"[DEBUG] Applied {mapped_count}/{len(self.field_mappings)} field mappings to context")

        # Add helper functions
        context['iff'] = lambda cond, true_val, false_val: true_val if cond else false_val
        context['cond'] = lambda cond, true_val, false_val: true_val if cond else false_val

        # Add efficient status mapping lookup functions
        context['status_lookup'] = lambda row, col: self._status_lookup(row, col)

        # Add semantic lookup functions for better readability
        context['get_sub_status'] = lambda row: self._status_lookup(row, 1)
        context['get_accountable'] = lambda row: self._status_lookup(row, 2)
        context['get_responsible'] = lambda row: self._status_lookup(row, 3)
        context['get_status_number'] = lambda row: self._status_lookup(row, 4)
        context['get_reporting_status'] = lambda row: self._status_lookup(row, 5)
        context['pd'] = pd
        context['np'] = np
        context['isna'] = pd.isna
        context['notna'] = pd.notna

        # Add None and empty string checks
        context['None'] = None
        context['True'] = True
        context['False'] = False

        # Add essential built-in functions
        context['str'] = str
        context['int'] = int
        context['float'] = float
        context['len'] = len
        context['min'] = min
        context['max'] = max
        context['abs'] = abs

        # Add status mapping variables from actual data
        if hasattr(self, 'status_mapping_df') and self.status_mapping_df is not None:
            for i in range(min(100, len(self.status_mapping_df))):
                for j in range(min(10, len(self.status_mapping_df.columns))):
                    try:
                        value = self.status_mapping_df.iloc[i, j] if i < len(self.status_mapping_df) and j < len(self.status_mapping_df.columns) else ""
                        context[f'status_mapping_{i}_{j}'] = str(value)
                    except:
                        context[f'status_mapping_{i}_{j}'] = ""
        else:
            # Fallback placeholder values
            for i in range(100):
                for j in range(10):
                    context[f'status_mapping_{i}_{j}'] = f"StatusValue_{i}_{j}"

        # Add special lookup functions for sub-status rules
        def packaging_status_lookup(po_razin):
            # Simplified packaging lookup - would normally check packaging_data
            return "06b. SCM Check Pending"

        def spd_status_lookup():
            # SPD status logic based on SPD field and booking form
            spd = row.get('SPD', '')
            booking_form = row.get('Booking Form Status', '')
            l2_spd = row.get('L2 SPD', '')

            if pd.isna(spd) or str(spd).strip() == "":
                if booking_form == "Not Sent":
                    if l2_spd in ["Not in SPD Sheet", "No SPD Blocker Mentioned"]:
                        return self._get_status_mapping_value(48)  # Map!G$48
                    else:
                        return self._get_status_mapping_value(49)  # Map!G$49
                else:
                    return self._get_status_mapping_value(50)  # Map!G$50
            else:
                return self._get_status_mapping_value(51)  # Map!G$51

        def fob_pickup_status_lookup():
            incoterms = row.get('Incoterms2', '')
            l2_pickup = row.get('L2 Pickup', '')

            if incoterms in ["DDP", "DAP"]:
                return self._get_status_mapping_value(54)  # Map!G$54
            elif l2_pickup == "No Blocker":
                return self._get_status_mapping_value(55)  # Map!G$55
            else:
                return self._get_status_mapping_value(56)  # Map!G$56

        def bl_approval_status_lookup():
            actual_shipping_date3 = row.get('Actual Shipping Date3', '')
            try:
                if pd.notna(actual_shipping_date3) and str(actual_shipping_date3).strip() != "":
                    shipping_date = pd.to_datetime(actual_shipping_date3)
                    if shipping_date > (pd.Timestamp.today() - pd.Timedelta(days=5)):
                        return self._get_status_mapping_value(64)  # Map!G$64
                    else:
                        return self._get_status_mapping_value(65)  # Map!G$65
                else:
                    return self._get_status_mapping_value(64)  # Default
            except:
                return self._get_status_mapping_value(64)

        def bl_payment_in_transit_lookup():
            inb_payment_approval = row.get('INB Payment Approval Status', '')
            if inb_payment_approval == "Pay":
                return self._get_status_mapping_value(66)  # Map!G$66
            elif inb_payment_approval == "On Hold":
                return self._get_status_mapping_value(67)  # Map!G$67
            elif inb_payment_approval == "Reject":
                return self._get_status_mapping_value(68)  # Map!G$68
            else:
                return self._get_status_mapping_value(69)  # Map!G$69

        def bl_payment_arrived_lookup():
            inb_payment_approval = row.get('INB Payment Approval Status', '')
            if inb_payment_approval == "Pay":
                return self._get_status_mapping_value(70)  # Map!G$70
            elif inb_payment_approval == "On Hold":
                return self._get_status_mapping_value(71)  # Map!G$71
            elif inb_payment_approval == "Reject":
                return self._get_status_mapping_value(72)  # Map!G$72
            else:
                return self._get_status_mapping_value(73)  # Map!G$73

        def telex_release_status_lookup():
            # Complex telex logic from old_main.py
            inb = row.get('INB#', '')
            if pd.isna(inb) or str(inb).strip() == "":
                return self._get_status_mapping_value(74)  # Map!G$74

            supplier_telex = row.get('Supplier Telex Status', '')
            sm_telex = row.get('SM Telex Status', '')
            ffw_telex = row.get('FFW Telex Status', '')
            batch_telex = row.get('Batch Telex', '')

            if supplier_telex == "Released":
                return self._get_status_mapping_value(75)  # Map!G$75
            elif sm_telex == "Released":
                return self._get_status_mapping_value(76)  # Map!G$76
            elif ffw_telex == "Released":
                return self._get_status_mapping_value(77)  # Map!G$77
            elif batch_telex == "Released":
                return self._get_status_mapping_value(78)  # Map!G$78
            else:
                return self._get_status_mapping_value(79)  # Map!G$79

        context['packaging_status_lookup'] = packaging_status_lookup
        context['spd_status_lookup'] = spd_status_lookup
        context['fob_pickup_status_lookup'] = fob_pickup_status_lookup
        context['bl_approval_status_lookup'] = bl_approval_status_lookup
        context['bl_payment_in_transit_lookup'] = bl_payment_in_transit_lookup
        context['bl_payment_arrived_lookup'] = bl_payment_arrived_lookup
        context['telex_release_status_lookup'] = telex_release_status_lookup

        # Add derived field functions
        def status_mapping_lookup(status, field):
            """Lookup value from status mapping by status and field"""
            if hasattr(self, 'status_mapping_df') and self.status_mapping_df is not None:
                # Find row where first column matches status
                try:
                    matches = self.status_mapping_df[self.status_mapping_df.iloc[:, 0] == status]
                    if not matches.empty and field in self.status_mapping_df.columns:
                        return str(matches[field].iloc[0])
                except:
                    pass
            return ""

        def extract_status_number(status):
            """Extract status number from current status"""
            import re
            if pd.isna(status) or str(status).strip() == "":
                return ""
            match = re.match(r'^([^\.]+)', str(status))
            return match.group(1) if match else ""

        context['status_mapping_lookup'] = status_mapping_lookup
        context['extract_status_number'] = extract_status_number

        return context

    def _get_status_mapping_value(self, row_index: int, col_index: int = 1) -> str:
        """
        Get value from status mapping at specific row and column.
        Mimics the Excel Map!G$XX pattern from old_main.py.
        """
        try:
            if hasattr(self, 'status_mapping_df') and self.status_mapping_df is not None:
                if row_index < len(self.status_mapping_df) and col_index < len(self.status_mapping_df.columns):
                    return str(self.status_mapping_df.iloc[row_index, col_index])
            return f"StatusValue_{row_index}_{col_index}"  # Fallback
        except:
            return f"StatusValue_{row_index}_{col_index}"
