# Customer Onboarding Checklist

## Objective
A standardized onboarding flow ensures every new NorthStar Rev life-sciences customer
reaches accurate Gross-to-Net (GTN) calculations and clean ERP posting without ad-hoc
shortcuts. Every implementation follows five gated phases tracked in the PS tracker.

## Phase 0: Kickoff and Discovery (Week 1)
- Confirm contracted scope: modules enabled (Chargebacks, Medicaid Rebates, Commercial
  Rebates, GTN Forecasting) and target ERP system.
- Assign the PS Implementation Owner, Integration Engineer, and Customer Executive
  Sponsor.
- Collect sample 12-month historical sales, wholesaler EDI 844/867, and product master
  datasets using synthetic or masked files during pre-build workshops.
- Publish the shared project timeline and target Go-Live date.

## Phase 1: Tenant and Sandbox Provisioning (Weeks 1-2)
- Provision isolated Sandbox and Production tenants in the customer's contracted region
  (`NA-East`, `NA-West`, `EMEA`, or `APAC`).
- Configure SAML 2.0 SSO with the customer identity provider and verify initial RBAC
  groups (`ps_readonly`, `ps_configurator`).
- Generate SFTP dropzones or OAuth 2.0 client credentials in Sandbox and validate
  connectivity.

## Phase 2: ERP Mapping and Dry Run (Weeks 3-5)
- Load Product Master (NDC-11, WAC, pack size) and Customer/Wholesaler DEA/HIN
  crosswalks.
- Map GL accounts, legal entities, and fiscal calendars to the ERP connector.
- Execute an end-to-end dry run of at least 1,000 synthetic transactions and resolve
  any `ERP-1004`, `ERP-2012`, or `NSR-FILE-309` mapping defects.

## Phase 3: UAT and Parallel Reconciliation (Weeks 6-8)
- Customer finance and contract analysts execute at least 25 scripted UAT test cases.
- Run one full parallel month-end close comparing NorthStar Rev GTN accruals against
  legacy spreadsheets; variance must be within `$0.01` per contract line.
- Obtain formal **UAT Sign-Off** from the customer VP of Revenue Accounting.

## Phase 4: Production Go-Live and Hypercare (Weeks 9-10)
- Complete the Production cutover checklist and verify smoke tests pass.
- Enter a mandatory **14-day Hypercare window** with daily 15-minute standups,
  priority ticket routing, and automated ERP reconciliation checks.
- Transition to Customer Success only after zero open SEV-1/SEV-2 defects remain.
