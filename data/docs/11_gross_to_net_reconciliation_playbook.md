# Gross-to-Net (GTN) Reconciliation Playbook

## Purpose
Life-sciences finance teams depend on NorthStar Rev to compute accurate net revenue
by deducting wholesaler chargebacks, 340B Public Health Service discounts, Medicaid
Drug Rebate Program (MDRP) accruals, and commercial payer rebates from gross invoice
sales. This playbook guides PS consultants through the monthly tie-out between the
NorthStar Rev sub-ledger and the customer ERP general ledger.

## Pre-Reconciliation Readiness Checks
Before comparing financial totals, confirm upstream data pipelines are complete:
- Zero files remain in `/inbound/quarantine/` from the target accounting month.
- API dead-letter queue (`DLQ`) depth is zero for invoice and credit-memo topics.
- All newly launched SKUs have active Wholesale Acquisition Cost (WAC), pack-size
  multipliers, and 11-digit NDC codes so `ERP-2012` rejections do not understate
  accrual reserves.

## Four-Step Tie-Out Procedure
1. **Verify Gross Sales Baseline**: Match NorthStar Rev gross invoiced sales by
   subsidiary and currency against the ERP Accounts Receivable billing register.
   Investigate currency discrepancies using `ERP-1004` FX rate logs.
2. **Validate Deduction Buckets**: Review separate accrual buckets for Chargebacks,
   Medicaid Rebates, Commercial Rebates, and Wholesaler Fee-for-Service using the
   canonical Looker *GTN Waterfall Summary* dashboard.
3. **Tie Sub-Ledger to General Ledger**: Compare net accrual journal exports against
   the ERP trial balance by legal entity, cost center, and liability GL account.
4. **Resolve Variances Above Tolerance**: Any bucket variance exceeding **`$0.01`**
   at the journal batch level must be drilled down by `contract_id` and `ndc11_code`.
   Frequent root causes include closed prior-period postings (`ERP-3045`) or manual
   adjustments booked outside NorthStar Rev (`ERP-4099`).

## Month-End Close Timeline
- **Business Day 1 (BD1) 17:00 UTC**: Freeze prior-month contract rate edits.
- **Business Day 2 (BD2) 18:00 UTC**: Run preliminary accrual cycle and clear all
  SEV-2 connector exceptions.
- **Business Day 3 (BD3) 23:59 UTC**: Final accrual lock and automated ERP journal
  posting, followed by CFO sign-off packet generation.
