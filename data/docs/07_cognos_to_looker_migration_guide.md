# Cognos-to-Looker Report Migration Guide

## Background and Goals
NorthStar Rev is consolidating legacy IBM Cognos BI reports into Looker to provide
governed LookML metrics, faster sub-second drill-downs, version-controlled metric
definitions, and tenant row-level security. Professional Services leads report
migration workshops during customer upgrades, quarterly health checks, and
implementation discovery phases.

## Four-Stage Migration Workflow
1. **Inventory and Usage Audit**: Export the Cognos catalog and inspect `last_used`
   timestamps from the PS `reports` registry. Reports unused for more than **90 days**
   are flagged for archival rather than migration unless Customer Finance designates
   them as annual statutory or government-pricing filings.
2. **Duplicate Detection**: Cross-check Cognos report titles, filters, and SQL
   definitions against existing Looker Explores. Any Cognos report whose metrics are
   already covered by a canonical Looker dashboard must be linked via `duplicate_of`
   to that Looker report ID and scheduled directly for retirement rather than rebuilt.
3. **LookML Build and Measure Parity**: Recreate required reports using canonical
   LookML views (`gt_net_accruals`, `chargeback_claims`, `rebate_invoices`, and
   `erp_journal_status`). Never embed hard-coded customer IDs or fiscal dates inside
   LookML filters; rely on Looker user attributes and dynamic parameter fields.
4. **Dual-Run Validation and Cutover**: Run the legacy Cognos report and the new
   Looker dashboard side-by-side over one complete month-end close cycle. Numeric
   totals (`gross_sales`, `net_revenue`, `rebate_accrual`, and `chargeback_reserve`)
   must match within **`$0.01` or `0.01%`** before Customer Finance signs off.

## Deprecation, Communication, and Sunset Policy
Once a Cognos report is validated as migrated or marked as a duplicate of a Looker
report:
- Display a prominent deprecation banner in Cognos containing the direct replacement
  Looker URL for **30 calendar days**.
- Disable scheduled Cognos PDF and CSV email bursts after Day 30 and export the legacy
  report XML specification to cold archive storage.
- **PS Target Milestone**: Retire 100% of duplicated Cognos reports (`duplicate_of IS
  NOT NULL`) prior to the **Q3 platform release freeze**, and verify every active
  owner in the `reports` table has been transitioned to Looker training.
