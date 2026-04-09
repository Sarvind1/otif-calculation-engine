import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Optional
import re


class DataTransformer:
    """
    Transform formatted data into derived datapoints for OTIF stage calculation.
    """
    
    def __init__(self, debug: bool = False):
        self.debug = debug
        
    def debug_print(self, message: str):
        """Print debug messages if debug mode is enabled."""
        if self.debug:
            print(f"[DataTransformer] {message}")
    
    def transform_all_data(self, df: pd.DataFrame, mappings: Dict) -> pd.DataFrame:
        """
        Execute all transformations on the formatted data.
        
        Args:
            df: Formatted dataframe from data_formatter
            mappings: Dictionary containing mapping tables
            
        Returns:
            Transformed dataframe with all derived fields
        """
        self.debug_print("Starting data transformation...")
        
        # Store mappings
        self.mappings = mappings
        
        # 1. Basic calculations
        df = self.calculate_basic_fields(df)
        
        # 2. Apply external mappings first (needed for other calculations)
        df = self.apply_external_mappings(df)
        
        # 3. Payment calculations
        df = self.calculate_payment_fields(df)
        df = self.calculate_payment_types(df)
        df = self.calculate_invoice_status(df)
        df = self.calculate_payment_status(df)
        df = self.apply_payment_approval_status(df)
        
        # 4. QC calculations
        df = self.calculate_qc_fields(df)
        
        # 5. Pickup and shipping
        df = self.calculate_pickup_status(df)
        df = self.calculate_shipping_status(df)
        
        # 6. Date calculations
        df = self.calculate_date_fields(df)
        
        # 7. Compliance
        df = self.calculate_compliance_status(df)
        
        # 8. Telex status
        df = self.calculate_telex_status(df)
        
        # 9. Vendor mappings
        df = self.apply_vendor_mappings(df)

        # 10. Additional status-specific fields
        df = self.calculate_status_specific_fields(df)

        self.debug_print(f"Transformation complete. Total columns: {len(df.columns)}")
        return df
    
    def calculate_basic_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate basic derived fields.
        """
        self.debug_print("Calculating basic fields...")
        
        # Vendor ID
        df['Vendor ID'] = df['po_vendor'].str.split(" ").str[0]
        
        # Marketplace grouping
        df["MP"] = df["marketplace_header"].apply(
            lambda x: "LATAM" if x in ["CO", "MX", "BR"] else x
        )
        
        # Pending units and value
        df["Pending Units"] = (
            df["quantity"].fillna(0).astype(int) - 
            df["quantity_fulfilled/received"].fillna(0).astype(int)
        )
        df["Pending Value"] = df["item_rate_eur"] * df["Pending Units"]
        
        # Key identifiers
        df["po_razin"] = df["document_number"].astype(str) + df["item"].astype(str)
        df["po_razin_id"] = df["po_razin"] + df["line_id"].astype(str)
        df["razin_mp"] = df["item"].astype(str) + df["marketplace_header"].astype(str)
        df["asin_mp"] = df["asin"].astype(str) + df["marketplace_header"].astype(str)
        df["razin_mp_vendor"] = (
            df["item"].astype(str).str.upper() + 
            df["marketplace_header"].astype(str) + 
            df["Vendor ID"].astype(str)
        )
        
        return df
    
    def apply_external_mappings(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply mappings from external data sources.
        """
        self.debug_print("Applying external mappings...")
        
        # Supplier Confirmation VP Check
        if 'supplier_confirmation' in self.mappings:
            supplier_conf = self.mappings['supplier_confirmation']
            df['Supplier Confirmation VP Check'] = df['document_number'].apply(
                lambda x: 'Available on VP' if x in supplier_conf['po_number'].values else 'Not Available on VP'
            )
        else:
            df['Supplier Confirmation VP Check'] = 'Not Available on VP'
        
        # INB# mapping
        if 'inb_data' in self.mappings:
            inb_data = self.mappings['inb_data']
            if 'PO&RAZIN&ID' in inb_data.columns and 'shipment_number' in inb_data.columns:
                inb_map = inb_data[['PO&RAZIN&ID', 'shipment_number']].drop_duplicates(
                    subset='PO&RAZIN&ID', keep='first'
                ).set_index('PO&RAZIN&ID')['shipment_number']
                df['INB#'] = df['po_razin_id'].map(inb_map).fillna("")
                
                # Additional INB fields
                for field, col_name in [
                    ('status', 'Status'),
                    ('substatus', 'Substatus'),
                    ('shipment_method', 'Shipment Method'),
                    ('actual_cargo_pick_up_date', 'Actual Pickup'),
                    ('actual_shipping_date', 'Actual Shipping Date3'),
                    ('actual_arrival_date', 'Actual Arrival Date'),
                    ('actual_delivery_date', 'Actual Delivery Date'),
                    ('expected_arrival_date', 'Expected Arrival Date')
                ]:
                    if field in inb_data.columns:
                        field_map = inb_data[['PO&RAZIN&ID', field]].drop_duplicates(
                            subset='PO&RAZIN&ID', keep='first'
                        ).set_index('PO&RAZIN&ID')[field]
                        df[col_name] = df['po_razin_id'].map(field_map).fillna("")
            else:
                df['INB#'] = ""
        else:
            df['INB#'] = ""
        
        # Batch data mappings
        if 'batch_data' in self.mappings:
            batch_data = self.mappings['batch_data']
            batch_fields = [
                ('actual_pickup_date', 'Actual pick-up date'),
                ('gate_in_date', 'Gate In Date'),
                ('actual_shipping_date', 'Actual Shipping Date'),
                ('cfs_cut_off', 'FOB Date'),
                ('incoterms', 'Incoterms2'),
                ('scr_date', 'SPD'),
                ('scrd_delay_reasons', 'SPD Delay Reason')
            ]
            
            for field, col_name in batch_fields:
                if field in batch_data.columns:
                    field_map = batch_data.set_index('batch_id')[field]
                    df[col_name] = df['batch_id'].map(field_map).fillna("")
        
        # PI Status mappings
        if 'pi_data' in self.mappings:
            pi_data = self.mappings['pi_data']
            if 'PO#' in pi_data.columns and 'status' in pi_data.columns:
                pi_map = pi_data[['PO#', 'status']].drop_duplicates(
                    subset='PO#', keep='first'
                ).set_index('PO#')['status']
                df['VP PI Status'] = df['document_number'].map(pi_map).fillna("03. PI Upload Pending")
        else:
            df['VP PI Status'] = "03. PI Upload Pending"
        
        # NS PI Status
        if 'pi_ns_data' in self.mappings:
            pi_ns = self.mappings['pi_ns_data']
            if 'po_number' in pi_ns.columns and 'status' in pi_ns.columns:
                ns_map = pi_ns[['po_number', 'status']].drop_duplicates(
                    subset='po_number', keep='first'
                ).set_index('po_number')['status']
                df['NS PI Status'] = df['document_number'].map(ns_map).fillna("Not Submitted")
        else:
            df['NS PI Status'] = "Not Submitted"
        
        # HS Code Status
        if 'hs_codes_data' in self.mappings:
            hs_data = self.mappings['hs_codes_data']
            if 'RAZINxMP' in hs_data.columns and 'HS Code Status' in hs_data.columns:
                hs_map = hs_data[['RAZINxMP', 'HS Code Status']].drop_duplicates(
                    subset='RAZINxMP', keep='first'
                ).set_index('RAZINxMP')['HS Code Status']
                df['HS Code'] = df['razin_mp'].map(hs_map).fillna("HS Code Missing")
        else:
            df['HS Code'] = "HS Code Missing"
        
        # Batch Sign-Off
        if 'pl_data' in self.mappings:
            pl_data = self.mappings['pl_data']
            if 'batch_id' in pl_data.columns and 'final_status' in pl_data.columns:
                pl_map = pl_data.drop_duplicates(subset='batch_id', keep='first'
                ).set_index('batch_id')['final_status']
                df['Batch Sign-Off'] = df['batch_id'].map(pl_map).fillna("14a. Documents Missing")
        else:
            df['Batch Sign-Off'] = "14a. Documents Missing"
        
        return df
    
    def calculate_payment_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Extract payment percentages from payment terms.
        """
        self.debug_print("Calculating payment fields...")
        
        # Extract PI, CI, BL percentages
        df['PI'] = df['supplier_payment_terms'].str.extract(r'(\d+)% PI')[0].astype(float).fillna(0)
        df['CI'] = df['supplier_payment_terms'].str.extract(r'(\d+)% CI')[0].astype(float).fillna(0)
        df['BL'] = df['supplier_payment_terms'].str.extract(r'(\d+)% BL')[0].astype(float).fillna(0)
        
        # Extract BL Days
        def extract_bl_days(term):
            try:
                match = re.search(r'BL (\d+)', str(term))
                if match:
                    value = int(match.group(1))
                    return value if value >= 45 else 0
                return 0
            except:
                return 0
        
        df["BL Days"] = df["supplier_payment_terms"].apply(extract_bl_days)
        
        return df
    
    def calculate_payment_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate payment types at line, batch, and INB levels.
        """
        self.debug_print("Calculating payment types...")
        
        # Line Payment Type
        df['Line Payment Type'] = df.apply(
            lambda row: "PI" if (row['PI'] == 100)
            else ("CI" if row['PI'] + row['CI'] == 100 
                  else ("BL" if row['PI'] + row['BL'] == 100 else "BL")),
            axis=1
        )
        
        # Batch Payment Type
        def func_batch_payment_type(row):
            if pd.isna(row['batch_id']) or row['batch_id'] == "":
                return row['Line Payment Type']
            else:
                filtered = df[df['batch_id'] == row['batch_id']]['Line Payment Type']
                if (filtered == 'BL').any():
                    return 'BL'
                else:
                    return row['Line Payment Type']
        
        df['Batch Payment Type'] = df.apply(func_batch_payment_type, axis=1)
        
        # INB Payment Type
        def func_inb_payment_type(row):
            if pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return row['Line Payment Type']
            else:
                filtered = df[df['INB#'] == row['INB#']]['Line Payment Type']
                if (filtered == 'BL').any():
                    return 'BL'
                else:
                    return row['Line Payment Type']
        
        df['INB Payment Type'] = df.apply(func_inb_payment_type, axis=1)
        
        return df
    
    def calculate_invoice_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate invoice submission status at different levels.
        """
        self.debug_print("Calculating invoice status...")
        
        # Line Invoice Submission Status
        df['Line Invoice Submission Status'] = df.apply(
            lambda row: "Submitted" if (
                (pd.notna(row.get("invoice_number")) and row.get("invoice_number") != "") or 
                row.get("BL Days", 0) != 0
            ) else "Not Submitted",
            axis=1
        )
        
        # Batch Invoice Submission Status
        def func_batch_invoice(row):
            if pd.isna(row.get('batch_id')) or row.get('batch_id') == "":
                return row['Line Invoice Submission Status']
            else:
                filtered = df[df['batch_id'] == row['batch_id']]['Line Invoice Submission Status']
                if (filtered == 'Not Submitted').any():
                    return 'Not Submitted'
                else:
                    return row['Line Invoice Submission Status']
        
        df['Batch Invoice Submission Status'] = df.apply(func_batch_invoice, axis=1)
        
        # INB Invoice Submission Status
        def func_inb_invoice(row):
            if pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return row['Line Invoice Submission Status']
            else:
                filtered = df[df['INB#'] == row['INB#']]['Line Invoice Submission Status']
                if (filtered == 'Not Submitted').any():
                    return 'Not Submitted'
                else:
                    return row['Line Invoice Submission Status']
        
        df['INB Invoice Submission Status'] = df.apply(func_inb_invoice, axis=1)
        
        return df
    
    def calculate_payment_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate payment status at different levels.
        """
        self.debug_print("Calculating payment status...")
        
        # Line Payment Status
        df['Line Payment Status'] = df.apply(
            lambda row: "Paid" if (
                row.get("invoice_status") == "Bill:Paid In Full" or
                (row.get("BL Days", 0) != 0 and row["Line Invoice Submission Status"] == "Submitted")
            ) else "Not Paid",
            axis=1
        )
        
        # Batch Payment Status
        def func_batch_payment(row):
            if pd.isna(row.get('batch_id')) or row.get('batch_id') == "":
                return row['Line Payment Status']
            else:
                filtered = df[df['batch_id'] == row['batch_id']]['Line Payment Status']
                if (filtered == 'Not Paid').any():
                    return 'Not Paid'
                else:
                    return row['Line Payment Status']
        
        df['Batch Payment Status'] = df.apply(func_batch_payment, axis=1)
        
        # INB Payment Status
        def func_inb_payment(row):
            if pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return row['Line Payment Status']
            else:
                filtered = df[df['INB#'] == row['INB#']]['Line Payment Status']
                if (filtered == 'Not Paid').any():
                    return 'Not Paid'
                else:
                    return row['Line Payment Status']
        
        df['INB Payment Status'] = df.apply(func_inb_payment, axis=1)
        
        return df
    
    def apply_payment_approval_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply payment approval status from payrun data.
        """
        self.debug_print("Applying payment approval status...")
        
        # Line Payment Approval Status
        if 'payrun' in self.mappings:
            payrun = self.mappings['payrun']
            if 'Inv#' in payrun.columns and 'Status' in payrun.columns:
                payrun_map = payrun[['Inv#', 'Status']].drop_duplicates(
                    subset='Inv#', keep='first'
                ).set_index('Inv#')['Status']
                df['Line Payment Approval Status'] = df['invoice_number'].map(payrun_map).fillna(
                    df['Line Payment Status'].apply(lambda x: "Pay" if x == "Paid" else "Not In Payment Sheet")
                )
                
                # PI Payment Status
                if 'PO No.' in payrun.columns:
                    pi_pay_map = payrun[['PO No.', 'Status']].rename(
                        columns={'PO No.': 'document_number'}
                    ).drop_duplicates(
                        subset='document_number', keep='first'
                    ).set_index('document_number')['Status']
                    df['PI Payment Status'] = df['document_number'].map(pi_pay_map).fillna("Not In Payment Sheet")
                else:
                    df['PI Payment Status'] = "Not In Payment Sheet"
            else:
                df['Line Payment Approval Status'] = df['Line Payment Status'].apply(
                    lambda x: "Pay" if x == "Paid" else "Not In Payment Sheet"
                )
                df['PI Payment Status'] = "Not In Payment Sheet"
        else:
            df['Line Payment Approval Status'] = df['Line Payment Status'].apply(
                lambda x: "Pay" if x == "Paid" else "Not In Payment Sheet"
            )
            df['PI Payment Status'] = "Not In Payment Sheet"
        
        # Batch Payment Approval Status
        def func_batch_payment_approval(row):
            filtered = df[df['batch_id'] == row['batch_id']]['Line Payment Approval Status']
            
            if pd.isna(row.get('batch_id')) or row.get('batch_id') == "":
                return row['Line Payment Approval Status']
            elif (filtered == 'Reject').any():
                return 'Reject'
            elif (filtered == 'Not In Payment Sheet').any():
                return 'Not In Payment Sheet'
            elif (filtered != 'Pay').any():
                return 'On Hold'
            else:
                return 'Pay'
        
        df['Batch Payment Approval Status'] = df.apply(func_batch_payment_approval, axis=1)
        
        # INB Payment Approval Status
        def func_inb_payment_approval(row):
            filtered = df[df['INB#'] == row['INB#']]['Line Payment Approval Status']
            
            if pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return row['Line Payment Approval Status']
            elif (filtered == 'Reject').any():
                return 'Reject'
            elif (filtered == 'Not In Payment Sheet').any():
                return 'Not In Payment Sheet'
            elif (filtered != 'Pay').any():
                return 'On Hold'
            else:
                return 'Pay'
        
        df['INB Payment Approval Status'] = df.apply(func_inb_payment_approval, axis=1)
        
        return df
    
    def calculate_qc_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate QC-related fields.
        """
        self.debug_print("Calculating QC fields...")
        
        # QC Stage
        df["QC Stage"] = pd.to_numeric(
            df['quality_control_status'].astype(str).str[0], 
            errors='coerce'
        ).fillna(1).astype(int)
        
        # QC Pending
        df["QC Pending"] = df["QC Stage"].apply(
            lambda x: "No" if x in [3, 6] else "Yes"
        )
        
        # Batch QC Pending
        def func_batch_qc_pending(row):
            batch_id = row.get('batch_id')
            if pd.isna(batch_id) or batch_id == "":
                return 'Yes'
            filtered = df[df['batch_id'] == batch_id]['QC Pending']
            if (filtered == 'Yes').any():
                return 'Yes'
            else:
                return row['QC Pending']
        
        df["Batch QC Pending"] = df.apply(func_batch_qc_pending, axis=1)
        
        # Max QC Date
        df['quality_control_date'] = pd.to_datetime(df['quality_control_date'], errors='coerce')
        
        def func_max_qc_date(row):
            if pd.isna(row.get('batch_id')) or row.get('batch_id') == "":
                return 'No Batch'
            
            qc_dates = df.loc[df['batch_id'] == row['batch_id'], 'quality_control_date']
            max_date = qc_dates.max()
            
            if isinstance(max_date, pd.Timestamp):
                return max_date
            else:
                return 'Not Scheduled'
        
        df['Max QC Date'] = df.apply(func_max_qc_date, axis=1)
        
        return df
    
    def calculate_pickup_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate pickup-related status fields.
        """
        self.debug_print("Calculating pickup status...")
        
        def func_batch_pickup_status(row):
            def is_non_empty(*fields):
                return any(pd.notna(row.get(field)) and str(row.get(field)).strip() != "" 
                          for field in fields)
            
            pickup_date = row.get('Actual pick-up date')
            
            if pd.isna(pickup_date) or str(pickup_date).strip() == "":
                if (is_non_empty('Gate In Date', 'Actual Shipping Date') or
                    is_non_empty('Actual Arrival Date', 'Actual Delivery Date') or
                    is_non_empty('Actual Pickup', 'Actual Shipping Date3') or
                    row.get('Status') in ["In Transit", "Received", "Partially Received"]):
                    return "Picked"
                else:
                    return "Not Picked"
            else:
                pickup_date = pd.to_datetime(pickup_date).date()
                return "Not Picked" if pickup_date >= datetime.today().date() else "Picked"
        
        df['Batch Pickup Status'] = df.apply(func_batch_pickup_status, axis=1)
        
        # VP Booking Status
        def func_vp_booking_status(row):
            if row['Batch Pickup Status'] == 'Picked':
                return 'Booked'
            
            if 'batch_data' in self.mappings and 'Booking Status' in self.mappings['batch_data'].columns:
                batch_data = self.mappings['batch_data']
                match = batch_data.loc[batch_data['batch_id'] == row['batch_id'], 'Booking Status']
                if not match.empty:
                    return match.values[0]
            
            return 'Not Booked'
        
        df['VP Booking Status'] = df.apply(func_vp_booking_status, axis=1)
        
        return df
    
    def calculate_shipping_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate shipping-related status fields.
        """
        self.debug_print("Calculating shipping status...")
        
        def func_shipping_status(row):
            def is_non_empty(*fields):
                return any(pd.notna(row.get(f)) and str(row.get(f)).strip() != "" 
                          for f in fields)
            
            if pd.isna(row.get('INB#')) or str(row.get('INB#')).strip() == "":
                return "Not Shipped"
            else:
                if (is_non_empty('Actual Shipping Date3') or
                    is_non_empty('Actual Arrival Date', 'Actual Delivery Date') or
                    is_non_empty('Actual Shipping Date') or
                    row.get('Status') in ["In Transit", "Received", "Partially Received"]):
                    return "Shipped"
                else:
                    return "Not Shipped"
        
        df['Shipping Status'] = df.apply(func_shipping_status, axis=1)
        
        # Booking Form Status (simplified)
        df['Booking Form Status'] = df.apply(
            lambda row: "Sent" if (
                row.get('Incoterms2') in ["DDP", "DAP"] or 
                row.get('Shipment Method') in ["Truck", "Air"]
            ) else "Not Sent",
            axis=1
        )
        
        return df
    
    def calculate_date_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate date-related fields including estimated delivery.
        """
        self.debug_print("Calculating date fields...")
        
        # Convert date columns
        date_cols = ['Gate In Date', 'Actual pick-up date', 'confirmed_crd',
                     'Actual Pickup', 'Actual Shipping Date3', 'Actual Arrival Date',
                     'Actual Delivery Date', 'planned_prd', 'FOB Date']
        
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors='coerce')
        
        def calculate_estimated_delivery(row):
            if pd.notna(row.get('Actual Delivery Date')):
                return row['Actual Delivery Date']
            elif pd.notna(row.get('Actual Arrival Date')):
                return row['Actual Arrival Date'] + timedelta(days=15)
            elif pd.notna(row.get('Actual Shipping Date3')):
                return row['Actual Shipping Date3'] + timedelta(days=40)
            elif pd.notna(row.get('Actual Pickup')):
                return row['Actual Pickup'] + timedelta(days=50)
            elif pd.notna(row.get('Gate In Date')):
                return row['Gate In Date'] + timedelta(days=45)
            elif pd.notna(row.get('Actual pick-up date')):
                return row['Actual pick-up date'] + timedelta(days=50)
            elif pd.notna(row.get('confirmed_crd')):
                return row['confirmed_crd'] + timedelta(days=45)
            elif pd.notna(row.get('planned_prd')):
                return row['planned_prd'] + timedelta(days=55)
            else:
                return datetime.today() + timedelta(days=100)
        
        df['Estimated OTIF Delivery Date'] = df.apply(calculate_estimated_delivery, axis=1)
        df['Estimated OTIF Delivery Date'] = pd.to_datetime(
            df['Estimated OTIF Delivery Date'], errors='coerce'
        ).dt.date
        
        return df
    
    def calculate_compliance_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate compliance-related fields.
        """
        self.debug_print("Calculating compliance status...")
        
        # Compliance Status mapping
        if 'compliance_hubspot' in self.mappings:
            comp = self.mappings['compliance_hubspot']
            if 'RAZIN&MP&Vendor' in comp.columns and 'compliance_status' in comp.columns:
                # Clean data
                comp = comp.copy()
                comp["RAZIN&MP&Vendor"] = comp["RAZIN&MP&Vendor"].str.strip()
                comp["compliance_status"] = comp["compliance_status"].str.strip()
                comp = comp[(comp["compliance_status"] != "") & (pd.notna(comp["compliance_status"]))]
                
                comp_map = comp[["RAZIN&MP&Vendor", "compliance_status"]].drop_duplicates(
                    subset="RAZIN&MP&Vendor", keep="first"
                ).set_index('RAZIN&MP&Vendor')['compliance_status']
                
                df['Compliance Status'] = df['razin_mp_vendor'].map(comp_map).fillna("Missing")
            else:
                df['Compliance Status'] = "Missing"
        else:
            df['Compliance Status'] = "Missing"
        
        # Batch Compliance
        batch_compliance_map = df.groupby("batch_id")["Compliance Status"].apply(
            lambda x: "Approved" if (x == "Approved").all() else "Pending Approval"
        )
        
        def get_batch_compliance(row):
            if row.get('Batch Pickup Status') == "Picked":
                return "Approved"
            elif pd.isna(row.get('batch_id')) or row.get('batch_id') == "":
                return row['Compliance Status']
            else:
                return batch_compliance_map.get(row['batch_id'], "Pending Approval")
        
        df["Batch Compliance"] = df.apply(get_batch_compliance, axis=1)
        
        return df
    
    def apply_vendor_mappings(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply vendor and team mappings.
        """
        self.debug_print("Applying vendor mappings...")
        
        # CM/SM/Team mapping
        if 'cm_sm_vendor_mapping' in self.mappings:
            vendor_map = self.mappings['cm_sm_vendor_mapping']
            # Convert Vendor ID to numeric for matching
            df['Vendor ID'] = pd.to_numeric(df['Vendor ID'], errors='coerce').astype('Int64')
            vendor_map['Vendor ID'] = pd.to_numeric(vendor_map['Vendor ID'], errors='coerce').astype('Int64')
            
            # Create mapping
            vendor_dict = vendor_map[['Vendor ID', 'CM', 'SM', 'Team']].drop_duplicates(
                subset='Vendor ID', keep='first'
            ).set_index('Vendor ID')
            
            df['CM'] = df['Vendor ID'].map(vendor_dict['CM']).fillna("")
            df['SM'] = df['Vendor ID'].map(vendor_dict['SM']).fillna("")
            df['Team'] = df['Vendor ID'].map(vendor_dict['Team']).fillna("")
        else:
            df['CM'] = ""
            df['SM'] = ""
            df['Team'] = ""
        
        # Placement Batch mapping
        if 'memo_mapping' in self.mappings:
            memo_map = self.mappings['memo_mapping']
            if 'Memo (Main)' in memo_map.columns and 'Summary Filter' in memo_map.columns:
                placement_map = memo_map.set_index('Memo (Main)')['Summary Filter']
                df['Placement Batch'] = df['scm_po_scm_memo'].map(placement_map).fillna("Other")
            else:
                df['Placement Batch'] = "Other"
        else:
            df['Placement Batch'] = "Other"
        
        # OTIF Focus mapping
        if 'asin_priority_mapping' in self.mappings:
            priority_map = self.mappings['asin_priority_mapping']
            if 'ASINxMP' in priority_map.columns and 'OTIF Focus' in priority_map.columns:
                focus_map = priority_map.drop_duplicates(
                    subset='ASINxMP', keep='first'
                ).set_index('ASINxMP')['OTIF Focus']
                df['OTIF Focus'] = df['asin_mp'].map(focus_map).fillna("Low")
            else:
                df['OTIF Focus'] = "Low"
        else:
            df['OTIF Focus'] = "Low"
        
        # PRD Delay Decision
        def prd_delay_decision(row):
            planned_prd = pd.to_datetime(row.get('planned_prd'), errors='coerce')
            first_prd = pd.to_datetime(row.get('first_prd'), errors='coerce')
            prd = pd.to_datetime(row.get('prd'), errors='coerce')
            accepted_prd = pd.to_datetime(row.get('accepted_prd'), errors='coerce')
            
            if (pd.notna(planned_prd) and pd.notna(first_prd) and 
                first_prd <= planned_prd + pd.Timedelta(days=7)):
                return "No Delay"
            elif (pd.notna(planned_prd) and pd.notna(prd) and 
                  prd <= planned_prd + pd.Timedelta(days=7)):
                return "No Delay"
            elif row.get('prd_status') in ["Auto-approved", "Approved by IM"] or pd.isna(first_prd):
                return "Agreed"
            elif (pd.notna(accepted_prd) and pd.notna(prd) and 
                  prd <= accepted_prd + pd.Timedelta(days=7)):
                return "Agreed"
            else:
                return "SM Action Pending"
        
        df["PRD Delay Decision"] = df.apply(prd_delay_decision, axis=1)
        
        return df
    
    def calculate_telex_status(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate telex release status from multiple sources.
        
        Args:
            df (pd.DataFrame): Input dataframe
            
        Returns:
            pd.DataFrame: Dataframe with telex status
        """
        self.debug_print("Calculating telex status...")
        
        # Supplier Telex Status
        def supplier_telex_status(row):
            if row.get('Substatus') == "Delivered" or pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return "Released"
            elif 'Joey Status' in row and pd.notna(row['Joey Status']):
                return row['Joey Status']
            else:
                return "Not Released"
        
        df['Supplier Telex Status'] = df.apply(supplier_telex_status, axis=1)
        
        # SM Telex Status
        def sm_telex_status(row):
            if row.get('Substatus') == "Delivered" or pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return "Released"
            elif 'Telex Tableau (Supplier)' in row and pd.notna(row['Telex Tableau (Supplier)']):
                return row['Telex Tableau (Supplier)']
            else:
                return "Not Released"
        
        df['SM Telex Status'] = df.apply(sm_telex_status, axis=1)
        
        # FFW Telex Status
        def ffw_telex_status(row):
            if row.get('Substatus') == "Delivered" or pd.isna(row.get('INB#')) or row.get('INB#') == "":
                return "Released"
            elif row.get('SM Telex Status') == "Released":
                return "Released"
            elif 'Muazam Status' in row and pd.notna(row['Muazam Status']):
                return row['Muazam Status']
            elif 'Telex Tableau (FFW)' in row and pd.notna(row['Telex Tableau (FFW)']):
                return row['Telex Tableau (FFW)']
            else:
                return "Not Released"
        
        df['FFW Telex Status'] = df.apply(ffw_telex_status, axis=1)
        
        # Batch Telex
        def batch_telex(row):
            if (row.get('Substatus') == "Delivered" or 
                pd.isna(row.get('batch_id')) or row.get('batch_id') == "" or
                row.get('FFW Telex Status') == "Released"):
                return "Released"
            elif 'Telex Batch Status' in row and pd.notna(row['Telex Batch Status']):
                return row['Telex Batch Status']
            else:
                return "Released"
        
        df['Batch Telex'] = df.apply(batch_telex, axis=1)

        return df

    def calculate_status_specific_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate additional fields specifically needed for status computation.
        """
        self.debug_print("Calculating status-specific fields...")

        # considered_for_anti_po - determine if line is considered for anti PO
        df['considered_for_anti_po'] = df.apply(
            lambda row: "Yes" if (
                row.get('Pending Units', 0) > 0 and
                row.get('final_status') not in ['Cancelled', 'Delivered'] and
                row.get('Batch Pickup Status') != 'Picked'
            ) else "No",
            axis=1
        )

        # MD_Blocker - Master Data blocker from master data mapping
        if 'master_data' in self.mappings:
            master_data = self.mappings['master_data']
            if 'razin_mp' in master_data.columns and 'Action' in master_data.columns:
                md_map = master_data.set_index('razin_mp')['Action']
                df['MD_Blocker'] = df['razin_mp'].map(md_map).fillna('No Blocker')
            else:
                df['MD_Blocker'] = 'No Blocker'
        else:
            df['MD_Blocker'] = 'No Blocker'

        # supplier_confirmation_status - status from supplier confirmation data
        if 'supplier_confirmation' in self.mappings:
            supplier_conf = self.mappings['supplier_confirmation']
            if 'po_number' in supplier_conf.columns and 'status' in supplier_conf.columns:
                supp_map = supplier_conf.drop_duplicates(
                    subset='po_number', keep='first'
                ).set_index('po_number')['status']
                df['supplier_confirmation_status'] = df['document_number'].map(supp_map).fillna('Pending Confirmation')
            else:
                df['supplier_confirmation_status'] = 'Pending Confirmation'
        else:
            df['supplier_confirmation_status'] = 'Pending Confirmation'

        # Packaging Status
        df['Packaging Status'] = df.get('packaging_status', 'Pending')

        # Transparency fields
        df['Transparency Check'] = df.apply(
            lambda row: "Yes" if row.get('marketplace_header') in ['US', 'UK', 'DE', 'FR', 'IT', 'ES'] else "No",
            axis=1
        )

        df['Transparency Pending'] = df.apply(
            lambda row: "Missing" if (
                row.get('Transparency Check') == 'Yes' and
                (pd.isna(row.get('transparency_label')) or row.get('transparency_label') == "")
            ) else "Not Required",
            axis=1
        )

        # Production fields
        df['prd'] = df.get('planned_prd', '')

        # Batch creation
        df['batch_id'] = df.get('batch_id', '')

        # QC Check Date
        df['QC_Check_Date'] = df.get('quality_control_date', '')

        # FOB Pickup Date
        df['FOB_Pickup_Date'] = df.get('FOB Date', '')

        # Telex Supplier Action
        df['Telex_Supplier_Action'] = df.apply(
            lambda row: "Supplier Action Required" if (
                row.get('Supplier Telex Status') != 'Released' and
                row.get('SM Telex Status') == 'Released'
            ) else "No Action Required",
            axis=1
        )

        # Stage calculations for calculated adjustments
        df['Stage20_calculated'] = df.apply(
            lambda row: row.get('FOB Date', '') if pd.notna(row.get('QC_Check_Date')) else '',
            axis=1
        )

        # Warehouse type
        df['wh_type'] = df.apply(
            lambda row: "Stock" if row.get('marketplace_header') in ['US', 'UK', 'DE', 'FR', 'IT', 'ES'] else "Cross Dock",
            axis=1
        )

        # L2 Status fields for sub-status calculations
        l2_fields = ['L2_G2', 'L2_QC', 'L2_Pickup', 'L2_SPD', 'L2_Compliance']
        for field in l2_fields:
            df[field] = 'Completed'  # Simplified default

        # Packaging Standard Status
        df['Packaging_Standard_Status'] = df.get('Packaging Status', 'Pending')

        # Additional fields needed for sub-status calculations
        df['prd_reconfirmation'] = df.get('prd_reconfirmation', 'No')

        # Missing columns that might not be in the base data
        additional_fields = {
            'INB Invoice Submission Status': 'Not Submitted',
            'INB Payment Status': 'Not Paid',
            'INB Payment Approval Status': 'Not In Payment Sheet',
            'Supplier Telex Status': 'Not Released',
            'SM Telex Status': 'Not Released',
            'FFW Telex Status': 'Not Released',
            'Batch Telex': 'Released',
        }

        for field, default_value in additional_fields.items():
            if field not in df.columns:
                df[field] = default_value

        return df


def transform_data(df: pd.DataFrame, mappings: Dict = None, debug: bool = False) -> pd.DataFrame:
    """
    Convenience function to transform data without instantiating the class.
    
    Args:
        df (pd.DataFrame): Formatted data from data_formatter
        mappings (Dict): Additional mappings needed
        debug (bool): Enable debug mode
        
    Returns:
        pd.DataFrame: Transformed dataframe
    """
    transformer = DataTransformer(debug=debug)
    return transformer.transform_all_data(df, mappings or {})


if __name__ == "__main__":
    print("Data Transformer Module - Ready for use")
    print("Usage: transformed_df = transform_data(formatted_df, mappings, debug=True)")