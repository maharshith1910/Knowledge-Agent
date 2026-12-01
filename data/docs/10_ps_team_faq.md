# Professional Services Team FAQ

## Operations and Release Windows
**Q: How long does a customer UAT sandbox refresh take?**
A: Automated weekly refreshes run every **Sunday at 02:00 UTC**. Ad-hoc refresh
requests submitted through the internal TDM portal complete within **4 business
hours**, provided no active UAT sign-off run is locked.

**Q: When is the standard weekend production release freeze?**
A: Production deployments freeze every **Friday at 18:00 UTC through Monday at 06:00
UTC**, plus the final **3 business days** of every calendar month during customer
Gross-to-Net close. Emergency hotfixes require VP of Engineering and PS Lead sign-off.

**Q: Which ERP systems have certified out-of-the-box NorthStar Rev connectors?**
A: Four platforms are certified: **SAP S/4HANA**, **Oracle NetSuite**, **Workday
Financials**, and **Microsoft Dynamics 365**.

## Data, Reporting, and Integrations
**Q: What is the acceptable variance during Cognos-to-Looker migration validation?**
A: Totals must agree within **`$0.01` or `0.01%`** across one complete parallel
month-end close before the Cognos report may be signed off as migrated.

**Q: What happens when a Cognos report duplicates an existing Looker dashboard?**
A: PS links the Cognos report's `duplicate_of` field to the canonical Looker report
ID, displays a 30-day deprecation banner in Cognos, and disables scheduled Cognos
email bursts after Day 30.

**Q: What is the Gross-to-Net daily accrual cutoff?**
A: Inbound ERP and wholesaler SFTP files must clear quarantine before **06:00 UTC**
to be included in the same-day morning GTN refresh; month-end close locks at **23:59
UTC on Business Day 3**.

**Q: Why did an ERP batch fail with `ERP-2012` when the NDC-11 looks valid in CSV?**
A: Spreadsheet tools often strip leading zeros from 11-digit NDC codes (turning
`00123456789` into `123456789`). Re-export with text formatting enforced and trigger
the nightly Product Master sync.

**Q: Can PS engineers run write SQL against customer production databases?**
A: No. Production database access is strictly **read-only (`SELECT` / `WITH`)** for
diagnostics. Corrections must execute via audited application workflows or DLQ replays.
