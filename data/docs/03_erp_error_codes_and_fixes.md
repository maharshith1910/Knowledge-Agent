# ERP Connector Error Codes and Remediation Guide

## Purpose
While NorthStar Rev gateway codes (`NSR-FILE-*` and `NSR-API-*`) describe transport
issues, connector error codes (`ERP-*`) reflect accounting, master-data, or posting
failures inside the customer's ERP. PS consultants should use this reference during
UAT and hypercare triage.

## Supported ERP Connectors
NorthStar Rev maintains certified connectors for four enterprise platforms: **SAP
S/4HANA**, **Oracle NetSuite**, **Workday Financials**, and **Microsoft Dynamics 365**.
Each connector translates NorthStar Rev accrual journals, rebate payouts, and
chargeback adjustments into ERP-native journal or credit documents.

## Error Code Catalog and Fixes
- **ERP-1004 (Currency Code Mismatch)**: The NorthStar Rev contract currency (for
  example, `USD`) does not match the customer legal entity ledger currency (`EUR`)
  without an active FX rate table. Fix: Confirm the daily spot rate feed is enabled
  and map the subsidiary `company_code` to the matching NorthStar Rev contract entity.
- **ERP-2012 (Unrecognized NDC-11 or GTIN Master Item)**: A rebate or chargeback line
  references an 11-digit National Drug Code (`ndc11`) that is inactive or missing in
  the ERP Item Master. Fix: Run the nightly Product Master sync job and verify
  leading zeros were not stripped by spreadsheet preprocessing.
- **ERP-3045 (Closed Accounting Fiscal Period)**: NorthStar Rev attempted to post an
  accrual adjustment to a prior month that Finance already closed in SAP or Workday.
  Fix: Enable **Auto-Roll to Next Open Period** in **Connector Settings > Posting
  Rules** or obtain Finance approval to temporarily reopen the adjustment period.
- **ERP-4099 (Duplicate External Invoice Reference)**: The ERP rejected a credit memo
  because `external_doc_ref` already exists. Fix: Check if a manual journal was booked
  during parallel run; mark the queued item as `RECONCILED_EXTERNALLY` in NorthStar
  Rev rather than forcing a duplicate post.
- **ERP-5018 (Cost Center or GL Account Inactive)**: The mapped rebate liability GL
  account was deactivated during an ERP chart-of-accounts reorganization. Fix: Update
  the GL crosswalk table in **Finance Setup > Account Mapping** and reprocess failed
  journals.

## Escalation Rules for ERP Connector Errors
PS engineers may resolve mapping issues in Sandbox directly, but all Production
chart-of-accounts or fiscal-period overrides require written approval from the
customer Controller or ERP Lead recorded on the support ticket.
