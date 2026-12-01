"""Generate reproducible mock markdown docs and SQLite data for NorthStar Rev.

Why this exists:
    The ps-knowledge-agent demo and offline evaluation suite need realistic
    Professional Services playbooks and operational records without touching any
    real customer or company data. Using a fixed random seed guarantees identical
    datasets across developer machines and CI runs.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_SEED = 42

CUSTOMERS_DATA: list[str] = [
    "HelixBio Therapeutics",
    "Vanguard MedTech",
    "Aurelia Pharma",
    "CuraGen Biologics",
    "Solstice Diagnostics",
    "Kestrel Life Sciences",
    "Boreal Genomics",
    "Meridian Surgical",
    "Veridian Oncology",
    "Cobalt Therapeutics",
    "Lumina Biosolutions",
    "Caldera Medical Devices",
    "ArborCell Pharma",
    "Nautilus Biopharma",
    "Halcyon Diagnostics",
    "Zephyr Vaccines",
    "Summit Spine Systems",
    "Stratos Molecular",
    "Cascadia Reagents",
    "Orion Biotech Labs",
    "Alderwood Pharma",
    "Beacon Health Devices",
    "Crescent Biologics",
    "Evergreen Life Sciences",
    "Harborview MedTech",
    "Juniper Therapeutics",
    "Keystone Diagnostics",
    "Northridge Pharma",
    "Pacific Cell Therapy",
    "Redwood Surgical",
]

PS_OWNERS: list[str] = [
    "Maya Lin",
    "Devon Brooks",
    "Priya Nair",
    "Lucas Meyer",
    "Hannah Ortiz",
    "Noah Patel",
    "Elena Rostova",
    "Caleb Vance",
]

REGIONS: list[str] = ["NA-East", "NA-West", "EMEA", "APAC"]
TIERS: list[str] = ["Enterprise", "Strategic", "Growth"]
ERP_SYSTEMS: list[str] = [
    "SAP S/4HANA",
    "Oracle NetSuite",
    "Workday Financials",
    "Microsoft Dynamics 365",
]
IMPL_STATUSES: list[str] = [
    "Discovery",
    "In Progress",
    "UAT",
    "Hypercare",
    "Live",
    "On Hold",
]
TICKET_CATEGORIES: list[str] = [
    "ERP Sync",
    "GTN Calculation",
    "Report Migration",
    "Access & SSO",
    "UAT Defect",
    "Onboarding",
]
TICKET_SEVERITIES: list[str] = ["SEV-1", "SEV-2", "SEV-3", "SEV-4"]
TICKET_STATUSES: list[str] = [
    "Open",
    "In Progress",
    "Waiting on Customer",
    "Resolved",
    "Closed",
]


def _build_docs() -> dict[str, str]:
    """Return 14 fictional NorthStar Rev PS markdown docs (300-600 words each)."""
    raw_docs = {
        "01_erp_file_based_exchange_runbook.md": """
        # ERP File-Based Data Exchange Runbook

        ## Purpose
        NorthStar Rev supports batch file-based integration for life-sciences customers whose
        ERP systems cannot expose outbound REST endpoints behind corporate firewalls. This
        runbook defines the standard SFTP dropzone layout, encryption rules, polling schedule,
        and operator triage steps for Professional Services (PS) engineers.

        ## Dropzone Architecture and Schedule
        Each customer tenant is provisioned with dedicated SFTP directories under
        `/sftp/<tenant_id>/inbound/` and `/sftp/<tenant_id>/outbound/`. Inbound invoice,
        chargeback, and wholesaler credit files must arrive as UTF-8 CSV or pipe-delimited
        XML encrypted with the NorthStar Rev tenant PGP public key (`*.csv.pgp`). Every data
        file must be paired with a `.sha256` manifest file containing the checksum of the
        decrypted payload.

        The NorthStar Rev File Collector polls `/inbound/` every 15 minutes at `:00`, `:15`,
        `:30`, and `:45` UTC. Files larger than 250 MB are split into 100 MB parts before
        staging. Successfully parsed batches move to `/inbound/archive/YYYY-MM-DD/` and emit
        an acknowledgement file in `/outbound/ack/`. Failed batches move to `/inbound/quarantine/`
        with a JSON error summary.

        ## Standard Operating Procedure for Failures
        1. Confirm whether the customer uploaded both the `.pgp` payload and the `.sha256`
           manifest within the same 5-minute upload window.
        2. Inspect the quarantine JSON summary in the NorthStar Rev Admin Console under
           **Integrations > File Collector > Quarantine**.
        3. Verify line endings (`LF` or `CRLF`) and confirm the header row matches schema
           version `v2.4`.
        4. Never edit customer payload files directly in `/inbound/`. Request a corrected
           re-transmission from the customer ERP team so audit trails remain intact.

        ## Common File-Based Error Codes and Fixes
        - **NSR-FILE-101 (Missing Manifest Checksum)**: The `.pgp` file arrived without a
          matching `.sha256` file after two consecutive 15-minute poll cycles. Fix: Ask the
          customer scheduler to upload the `.pgp` file first and the `.sha256` file last as an
          atomic trigger.
        - **NSR-FILE-204 (PGP Decryption Failure)**: The payload was encrypted with an expired
          or wrong-environment key (for example, Sandbox key used in Production). Fix: Download
          the active Production public key fingerprint from **Security > PGP Keys** and update
          the customer SFTP job.
        - **NSR-FILE-309 (Schema Column Mismatch)**: Required column `ndc11_code` or
          `wholesaler_dea` is missing or shifted. Fix: Validate the header against schema
          `v2.4` and disable unquoted commas in product description fields.
        - **NSR-FILE-412 (Duplicate Batch Sequence)**: A file with the same `batch_id` was
          already committed within the last 72 hours. Fix: Confirm whether it was an
          accidental re-upload; if intentional, have the customer increment `batch_id`.

        ## Retry Policy and Escalation
        Transient SFTP network drops are automatically retried 3 times at 20-minute intervals.
        If a daily batch remains quarantined for more than 4 hours past the 06:00 UTC cutoff,
        page the on-call Integration Engineer via `#ps-erp-alerts` and log a SEV-2 ticket.
        """,
        "02_erp_api_based_exchange_runbook.md": """
        # ERP API-Based Data Exchange Runbook

        ## Overview
        Real-time and near-real-time customers connect their ERP to NorthStar Rev using the
        bidirectional REST Integration Gateway (`/api/v2/erp/`). API-based exchange is
        recommended for Gross-to-Net (GTN) accrual postings, 340B chargeback validations, and
        immediate invoice status updates.

        ## Authentication and Request Standards
        All inbound and outbound calls authenticate using OAuth 2.0 Client Credentials with
        short-lived bearer tokens (TTL 3,600 seconds) scoped per tenant. Every mutating
        `POST` or `PUT` call must include:
        - `Authorization: Bearer <token>`
        - `X-Tenant-Id: <tenant_slug>`
        - `X-Idempotency-Key: <uuid_v4>` (retained for 24 hours to prevent double posting)

        Batch endpoints accept at most 500 records per request and enforce a maximum payload
        size of 5 MB. Standard tenant rate limits are 120 requests per minute with a burst
        allowance of 20 requests over 5 seconds.

        ## Verification Checklist During Incidents
        1. Open **Integrations > API Gateway Logs** and filter by `correlation_id`.
        2. Check whether the failure occurred on inbound push (ERP -> NorthStar Rev) or
           outbound webhook/callback (NorthStar Rev -> ERP).
        3. Verify token expiration and confirm the customer client secret has not rotated
           outside the scheduled 90-day window.
        4. Test connectivity against the Sandbox endpoint before replaying Production queues.

        ## Common API Error Codes and Fixes
        - **NSR-API-401 (Invalid or Expired OAuth Token)**: Returned when clock skew exceeds
          60 seconds or a stale token is cached. Fix: Clear the ERP middleware token cache
          and request a fresh token from `/oauth/token`.
        - **NSR-API-422 (Validation Error in Business Payload)**: One or more line items
          failed schema checks (such as negative `gross_amount` without a `credit_memo`
          flag). Fix: Inspect the `field_errors` array in the JSON response and correct the
          mapping rule in the ERP adapter.
        - **NSR-API-429 (Rate Limit Exceeded)**: The ERP middleware exceeded 120 req/min.
          Fix: Respect the `Retry-After` header (in seconds), enable exponential backoff with
          jitter, and group single-record calls into 500-record batch payloads.
        - **NSR-API-503 (Downstream ERP Adapter Unavailable)**: Maintenance window or circuit
          breaker tripped after 5 consecutive timeouts. Fix: Events stay safely in the dead-letter
          queue for 72 hours; once health checks return `200 OK`, trigger **Replay DLQ**.

        ## Monitoring and Replay SLAs
        Dead-letter queue (DLQ) depth above 1,000 messages triggers a PagerDuty alert to the
        assigned PS Integration Lead. Replays must run in chronological order with a cap of
        60 requests per minute so production ERP queues are not saturated during business hours.
        """,
        "03_erp_error_codes_and_fixes.md": """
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
        """,
        "04_customer_onboarding_checklist.md": """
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
        """,
        "05_test_automation_playwright_guidelines.md": """
        # Test Automation Guidelines: Playwright

        ## Purpose
        Consistent Playwright patterns keep NorthStar Rev's end-to-end UI suite fast,
        maintainable, and trustworthy across customer implementations. Flaky UI tests erode
        release confidence and delay Go-Live cutovers for enterprise finance teams.

        ## Repository Structure and Page Objects
        All browser tests live under `tests/e2e/` and are split into two layers:
        - **Page Object Model (POM) classes** in `tests/e2e/pages/` wrap selectors and user
          workflows such as creating a chargeback dispute, approving an accrual batch, or
          filtering the ERP Quarantine Console.
        - **Spec files** in `tests/e2e/specs/` express business assertions without touching raw
          CSS or DOM internals. If a button label or layout wrapper changes, engineers update
          only one Page Object file instead of dozens of test specs.

        ## Selector and Locator Strategy
        1. Prefer explicit `data-testid` attributes (`page.get_by_test_id("submit-accrual")`)
           followed by accessible role selectors (`get_by_role("button", name="Approve")`).
        2. Never write fragile CSS chains (`div > span:nth-child(3)`) or XPath expressions
           coupled to layout wrappers or Tailwind utility classes.
        3. Require every new interactive control in the NorthStar Rev UI to ship with a stable
           `data-testid` before the pull request passes frontend code review.

        ## Waiting and Determinism Rules
        - Strictly prohibit fixed sleeps (`wait_for_timeout(3000)`). Instead, wait on explicit
          UI states (`expect(locator).to_be_visible()`) or specific API responses
          (`page.wait_for_response("**/api/v2/accruals**")`).
        - Start every test with an isolated authenticated storage state or fresh API-seeded
          record so tests never depend on execution order or mutate shared customer rows.
        - Run all browser assertions in UTC timezone (`timezone_id="UTC"`) and fixed locale
          (`en-US`) to prevent date-boundary and currency-formatting failures around month-end.

        ## CI Execution, Artifacts, and Flake Policy
        - Pull-request smoke checks run headless Chromium across **4 parallel CI shards** and
          must finish in under **8 minutes**. Full nightly regression adds WebKit and Firefox.
        - Configure Playwright to capture `trace="retain-on-failure"`,
          `screenshot="only-on-failure"`, and `video="retain-on-failure"` so PS QA engineers
          can diagnose failures offline using `playwright show-trace`.
        - Enable at most `retries=1` in CI; local development runs with `retries=0` so timing
          bugs surface immediately during authoring.
        - **48-Hour Flake Quarantine Policy**: Any test that fails intermittently twice in 7
          calendar days must be tagged `@quarantine` with a linked Jira/PS ticket and either
          repaired or deleted within **48 business hours**.
        """,
        "06_test_data_management_guidelines.md": """
        # Test Data Management (TDM) Guidelines

        ## Core Principle: Zero Real Data in Non-Production
        NorthStar Rev enforces a strict ban on copying unmasked customer production data,
        real patient identifiers, or actual pharmaceutical contract pricing into local
        developer machines, QA sandboxes, or CI pipelines. All automated and manual testing
        must rely on synthetic or deterministically masked datasets so commercial pricing
        confidentiality and healthcare compliance obligations are never put at risk.

        ## Synthetic Data Generation Standards
        - Use deterministic generator scripts seeded with a fixed value (default `seed=42`) so
          every engineer, PS consultant, and CI worker sees identical company names, NDC-11
          codes, wholesaler DEA numbers, and invoice amounts.
        - Fictional customer entities (such as *HelixBio Therapeutics*, *Vanguard MedTech*, and
          *Aurelia Pharma*) must never collide with real pharmaceutical manufacturers, GPOs,
          or distributors.
        - Include boundary edge cases in every baseline seed: leap-year effective dates
          (`2024-02-29`), zero-dollar credit memos, negative restatement adjustments,
          multi-currency contracts (`USD`/`EUR`), and inactive NDC-11 items to exercise
          `ERP-2012` validation paths.
        - Keep synthetic contract tiers realistic (for example, 12% base Medicaid unit rebate
          and 5% wholesaler fee-for-service) while clearly tagging tenant metadata with
          `environment_type=synthetic`.

        ## Sandbox Refresh and Masking Cadence
        - **Weekly Automated Refresh**: Non-production UAT sandboxes refresh every **Sunday at
          02:00 UTC** from the versioned synthetic golden snapshot.
        - **On-Demand Refresh SLA**: PS engineers requesting a clean customer implementation
          sandbox receive a reset within **4 business hours** via the internal TDM portal.
        - If a customer supplies sample files during Phase 0 discovery, the TDM scrubber must
          run before ingestion to hash tax IDs with HMAC-SHA256, replace contact emails with
          `@example.invalid`, redact free-text memo fields, and shift transaction dates while
          preserving fiscal-quarter alignment.

        ## Verification, Retention, and Cleanup Gates
        Before any branch merges to `main`, automated CI checks verify that no `.db`, `.csv`,
        or fixture file contains real customer domains, live SFTP hostnames, or production
        OAuth secrets. Ephemeral SQLite and ChromaDB test stores must be created inside
        temporary directories (`tmp_path`) and discarded automatically when tests exit.
        """,
        "07_cognos_to_looker_migration_guide.md": """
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
        """,
        "08_sql_style_guide.md": """
        # NorthStar Rev SQL Style Guide

        ## Purpose
        Clean, predictable SQL prevents silent calculation errors in Gross-to-Net analytics
        and makes LookML derived tables, SQLite diagnostic queries, and PS troubleshooting
        snippets straightforward to peer-review. All SQL scripts, database migrations, and
        agent-generated read-only queries must follow these standards.

        ## Formatting and Naming Conventions
        - Use `UPPERCASE` for SQL keywords (`SELECT`, `FROM`, `WHERE`, `JOIN`, `GROUP BY`,
          `HAVING`, `ORDER BY`) and `snake_case` for all table names, column names, and CTE
          aliases.
        - Prefer **Common Table Expressions (CTEs)** over deeply nested subqueries so each
          transformation stage has a clear business name (for example, `active_customers`,
          `open_sev1_tickets`, `cognos_duplicates`).
        - List explicit column names in `SELECT` statements; reserve `SELECT *` strictly for
          quick interactive inspection paired with a small `LIMIT`.
        - Always write explicit join keywords (`INNER JOIN`, `LEFT JOIN`) rather than comma
          joins in the `FROM` clause, and qualify every column with a short, meaningful table
          alias whenever two or more tables are joined.

        ## Data Types, Dates, and Financial Precision
        - Store monetary values as integer minor units (cents) or `NUMERIC(14, 2)`—never
          binary floating-point `REAL` or `FLOAT` in production financial ledgers.
        - Store all timestamps in **UTC ISO-8601 format** (`YYYY-MM-DDTHH:MM:SSZ`) and
          calendar dates as `YYYY-MM-DD` so lexicographical sorting matches chronological order.
        - Guard every ratio or percentage calculation against division by zero using
          `NULLIF(denominator, 0)` and document rounding rules (half-up to 2 decimal places).

        ## Read-Only Diagnostic Query Guardrails
        PS engineers and automated RAG tools querying the operational SQLite database or
        warehouse replicas must obey strict read-only safety rules:
        - Permit only single-statement `SELECT` or `WITH ... SELECT` queries.
        - Prohibit `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `ATTACH`,
          `DETACH`, and state-changing `PRAGMA` statements.
        - Apply a default `LIMIT 100` on unbounded row listings so large ticket or invoice
          tables never overwhelm agent context windows or UI memory.
        - Never interpolate unescaped user strings directly into SQL; use parameterized
          queries or strict allow-listed query validators in application code.
        """,
        "09_incident_escalation_policy.md": """
        # Incident Escalation Policy

        ## Purpose and Scope
        This policy defines how NorthStar Rev Professional Services classifies, acknowledges,
        escalates, and reviews production and UAT incidents across all customer regions
        (`NA-East`, `NA-West`, `EMEA`, `APAC`). Fast, predictable communication prevents missed
        Gross-to-Net close deadlines and audit findings.

        ## Severity Definitions and Response SLAs
        - **SEV-1 (Critical Production Outage)**: Production tenant unreachable, Gross-to-Net
          month-end close blocked, or active data corruption affecting live ERP journal posting.
          - Initial acknowledgement: **15 minutes**
          - Workaround or mitigation target: **1 hour**
          - Stakeholder status cadence: Every **30 minutes** in `#inc-war-room`
        - **SEV-2 (High / Major Degradation)**: Daily ERP batch delayed more than 4 hours past
          cutoff, SAML SSO login failing for a subset of users, or Looker reporting lagging
          during month-end close week.
          - Initial acknowledgement: **30 minutes**
          - Workaround or mitigation target: **4 hours**
          - Stakeholder status cadence: Every **2 hours**
        - **SEV-3 (Medium / Non-Blocking)**: Single non-critical report discrepancy, UAT
          environment defect, or intermittent API warning (`NSR-API-429`) recovering cleanly
          via automated retries.
          - Initial acknowledgement: **4 business hours**
          - Resolution target: **3 business days**
        - **SEV-4 (Low / Advisory)**: How-to question, cosmetic UI alignment issue, or future
          enhancement request.
          - Initial acknowledgement: **1 business day**

        ## Escalation Path and War-Room Protocol
        1. Tier-1 PS Support logs the ticket with tenant ID, customer tier, `correlation_id`,
           and exact gateway or connector error code (`NSR-*` or `ERP-*`).
        2. For SEV-1 and SEV-2 incidents, trigger PagerDuty service `ps-oncall-primary` and
           open a dedicated incident bridge and Slack channel within **10 minutes**.
        3. Appoint an Incident Commander (IC) and a Communications Lead so engineers debug
           without fielding ad-hoc status pings.
        4. If root cause is not isolated within **45 minutes** for a SEV-1, escalate to
           `eng-platform-lead` and notify the VP of Professional Services.

        ## Post-Incident Review
        Every SEV-1 and SEV-2 incident requires a blameless Root Cause Analysis (RCA) document
        published within **48 business hours** of resolution, complete with timeline, root
        cause, and concrete preventive action items.
        """,
        "10_ps_team_faq.md": """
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
        """,
        "11_gross_to_net_reconciliation_playbook.md": """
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
        """,
        "12_uat_and_cutover_runbook.md": """
        # UAT and Production Cutover Runbook

        ## Purpose
        A disciplined cutover plan prevents missed invoices, stalled SFTP drops, and duplicate
        rebate postings when transitioning a NorthStar Rev customer from UAT into Production.
        Every PS Implementation Owner must complete this runbook before flipping live ERP
        schedules.

        ## Pre-Cutover Timeline
        - **T-72 Hours (Config Freeze)**: Freeze all mapping and LookML edits in UAT. Export
          validated ERP connector mappings, GL crosswalks, RBAC groups, and Looker folder
          permissions using the Configuration Promoter CLI (`nsr-promote export`).
        - **T-24 Hours (Credential Dry Run)**: Perform a live handshake test in Production
          verifying OAuth 2.0 client credentials, SFTP SSH keys, and Production PGP public
          key fingerprints (`NSR-FILE-204` prevention) using a zero-dollar synthetic payload.
        - **T-4 Hours (Go/No-Go Gate)**: Hold the readiness checkpoint with the PS Owner,
          Integration Engineer, and Customer ERP Lead. Confirm formal UAT sign-off from the
          customer VP of Revenue Accounting is attached to the implementation record.

        ## Cutover Execution Sequence
        1. Promote the signed UAT configuration bundle to Production and lock schema version
           `v2.4` on the File Collector and REST Gateway.
        2. Enable scheduled ERP integration jobs (15-minute SFTP polling or API webhook
           subscriptions) and verify the initial Product Master sync completes cleanly.
        3. Run the **Production Smoke Suite**: validate SAML 2.0 SSO login for two customer
           users, confirm `/api/v2/health` returns `200 OK`, and check one sample Looker
           dashboard renders without permission errors.
        4. Open the **14-day Hypercare** tracking board and schedule daily 15-minute triage
           calls.

        ## Mandatory Rollback Triggers
        Pause integration schedules and roll back to maintenance mode if any of the following
        occur within the first 2 hours post-cutover:
        - API gateway `5xx` or payload validation (`NSR-API-422`) error rate exceeds **1.0%**.
        - ERP journal sync lag exceeds **30 minutes** with rising DLQ depth.
        - Any SEV-1 data integrity or duplicate-posting defect (`ERP-4099`) appears in GL tie-out.
        """,
        "13_customer_tier_sla_matrix.md": """
        # Customer Tier and SLA Matrix

        ## Overview
        NorthStar Rev structures Professional Services delivery and ongoing support commitments
        across three commercial tiers: **Enterprise**, **Strategic**, and **Growth**. PS
        consultants must always verify a customer's `tier` and `region` in the operational
        database before committing to custom workshops, dedicated weekend cutover staffing,
        or off-hours testing windows.

        ## Tier Commitments and Entitlements
        - **Enterprise Tier**:
          - Dedicated Technical Account Manager (TAM) and named Integration Engineer.
          - **24x7** coverage for both SEV-1 and SEV-2 incidents during customer month-end
            close weeks (BD1 through BD5).
          - Quarterly Business Reviews (QBRs) covering platform adoption, ticket trends, and
            Cognos-to-Looker migration progress.
          - Up to **40 hours per quarter** of advisory configuration, custom LookML explores,
            and ERP mapping tuning included in subscription.
          - Priority sandbox refresh queue with **2-business-hour** target turnaround during
            active UAT cycles.
        - **Strategic Tier**:
          - Shared regional TAM pod covering extended business hours (`08:00-20:00` local
            time in `NA-East`, `NA-West`, `EMEA`, or `APAC`).
          - **24x7** SEV-1 coverage; extended business-hours SEV-2 coverage.
          - Semi-annual business reviews and certified standard ERP connector templates.
          - Up to **16 hours per quarter** of advisory configuration and report assistance.
        - **Growth Tier**:
          - Pooled PS support queue during standard regional business hours (`09:00-17:00`).
          - **24x7** SEV-1 automated paging; business-hours SEV-2 and SEV-3 handling.
          - Self-service Looker starter pack, onboarding templates, and monthly office-hours
            webinars.

        ## Hypercare and Escalation Alignment
        Regardless of commercial tier, every newly launched customer receives **14 calendar
        days of Hypercare** immediately after Production Go-Live. During Hypercare, all
        implementation-related defects are routed directly to the implementation owner and
        elevated to **SEV-2 minimum priority** until zero blocking issues remain. Any tier
        exception requires written approval from the Regional PS Director.

        ## Pre-Engagement Verification Checklist
        Before quoting custom implementation timelines, PS owners query the `customers` and
        `implementations` tables to confirm active contract tier, regional coverage timezone,
        and prior open SEV-1 or SEV-2 tickets that could impact bandwidth.
        """,
        "14_security_and_access_provisioning.md": """
        # Security and Access Provisioning Runbook

        ## Principle of Least Privilege
        NorthStar Rev Professional Services handles sensitive commercial pricing tiers,
        government rebate logic, and financial ledger integrations. Every internal engineer
        and customer operator must receive the minimum Role-Based Access Control (RBAC)
        permissions needed for their task, authenticated via Single Sign-On and governed by
        time-bounded privilege elevation.

        ## Standard RBAC Roles
        - **ps_readonly**: View Looker dashboards, API Gateway logs, SFTP quarantine
          summaries, and execute read-only SQLite/warehouse diagnostic queries (`SELECT` and
          `WITH` only). Cannot edit mappings, rotate secrets, or trigger DLQ replays.
        - **ps_configurator**: Manage Sandbox ERP mappings, upload synthetic UAT datasets,
          and author LookML development branches. Blocked from Production write actions unless
          paired with an approved change ticket.
        - **ps_release_admin**: Promote signed UAT configuration snapshots during approved
          cutover windows and replay Production dead-letter queues with dual-control peer
          review from a second engineer.

        ## Authentication and Credential Rotation Standards
        - All customer and PS personnel must authenticate via **SAML 2.0 SSO** with
          multi-factor authentication (MFA) enforced at the identity provider; local password
          logins are permanently disabled in Production tenants.
        - OAuth 2.0 client secrets, SFTP SSH keys, and tenant PGP encryption keys must rotate
          every **90 calendar days**. Automated warnings post to `#ps-security-ops` at Day 75
          and Day 85 to prevent sudden `NSR-API-401` or `NSR-FILE-204` outages.
        - Temporary Production elevation (`ps_release_admin`) automatically expires after
          **4 hours** and cannot be renewed without a fresh ticket justification.
        - Offboarded contractors and customer analysts are de-provisioned automatically via
          SCIM within **1 hour** of IdP group removal.

        ## Audit Logging and Retention
        Every SQL diagnostic query, DLQ replay, RBAC role grant, and secret rotation writes
        an immutable JSON audit event containing actor email, `tenant_id`, UTC timestamp, and
        support ticket ID, retained in write-once storage for **7 years**. Quarterly access
        reviews run on the first Monday of each quarter to certify active PS role assignments.
        """,
    }
    return {name: textwrap.dedent(body).strip() + "\n" for name, body in raw_docs.items()}


def write_markdown_docs(docs_dir: Path) -> list[tuple[str, int]]:
    """Write all fictional NorthStar Rev markdown docs and return word counts."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, int]] = []
    for filename, content in _build_docs().items():
        path = docs_dir / filename
        path.write_text(content, encoding="utf-8")
        word_count = len(content.split())
        results.append((filename, word_count))
    return results


def _create_schema(conn: sqlite3.Connection) -> None:
    """Create a fresh SQLite schema so repeated script runs stay idempotent."""
    conn.executescript(
        """
        PRAGMA foreign_keys = ON;

        DROP TABLE IF EXISTS tickets;
        DROP TABLE IF EXISTS implementations;
        DROP TABLE IF EXISTS reports;
        DROP TABLE IF EXISTS customers;

        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            region TEXT NOT NULL,
            tier TEXT NOT NULL
        );

        CREATE TABLE implementations (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL REFERENCES customers(id),
            status TEXT NOT NULL,
            erp_system TEXT NOT NULL,
            go_live_date TEXT NOT NULL,
            owner TEXT NOT NULL
        );

        CREATE TABLE tickets (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL REFERENCES customers(id),
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            opened_at TEXT NOT NULL,
            resolved_at TEXT
        );

        CREATE TABLE reports (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            platform TEXT NOT NULL,
            owner TEXT NOT NULL,
            last_used TEXT NOT NULL,
            duplicate_of INTEGER REFERENCES reports(id)
        );
        """
    )


def _seed_customers(conn: sqlite3.Connection, rng: random.Random) -> list[int]:
    """Insert 30 fictional life-sciences customers and return their IDs."""
    rows = [
        (idx, name, rng.choice(REGIONS), rng.choices(TIERS, weights=[3, 4, 3], k=1)[0])
        for idx, name in enumerate(CUSTOMERS_DATA, start=1)
    ]
    conn.executemany(
        "INSERT INTO customers (id, name, region, tier) VALUES (?, ?, ?, ?);",
        rows,
    )
    return [row[0] for row in rows]


def _seed_implementations(
    conn: sqlite3.Connection,
    rng: random.Random,
    customer_ids: list[int],
    count: int = 40,
) -> None:
    """Insert 40 ERP implementations across the seeded customers."""
    base_date = datetime(2025, 1, 15, tzinfo=UTC)
    rows = []
    for idx in range(1, count + 1):
        # Guarantee every customer gets at least one implementation before adding extras.
        customer_id = (
            customer_ids[idx - 1]
            if idx <= len(customer_ids)
            else rng.choice(customer_ids)
        )
        go_live = base_date + timedelta(days=rng.randint(0, 720))
        rows.append(
            (
                idx,
                customer_id,
                rng.choice(IMPL_STATUSES),
                rng.choice(ERP_SYSTEMS),
                go_live.strftime("%Y-%m-%d"),
                rng.choice(PS_OWNERS),
            )
        )
    conn.executemany(
        """
        INSERT INTO implementations (id, customer_id, status, erp_system, go_live_date, owner)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        rows,
    )


def _seed_tickets(
    conn: sqlite3.Connection,
    rng: random.Random,
    customer_ids: list[int],
    count: int = 200,
) -> None:
    """Insert 200 support tickets with realistic severity and resolution timestamps."""
    start_dt = datetime(2026, 1, 1, 8, 0, 0, tzinfo=UTC)
    rows = []
    for idx in range(1, count + 1):
        opened = start_dt + timedelta(days=rng.randint(0, 320), hours=rng.randint(0, 23))
        status = rng.choices(TICKET_STATUSES, weights=[2, 2, 1, 3, 4], k=1)[0]
        resolved_at: str | None = None
        if status in {"Resolved", "Closed"}:
            resolved = opened + timedelta(hours=rng.randint(2, 168))
            resolved_at = resolved.strftime("%Y-%m-%dT%H:%M:%SZ")

        severity = rng.choices(TICKET_SEVERITIES, weights=[1, 3, 5, 3], k=1)[0]
        rows.append(
            (
                idx,
                rng.choice(customer_ids),
                rng.choice(TICKET_CATEGORIES),
                severity,
                status,
                opened.strftime("%Y-%m-%dT%H:%M:%SZ"),
                resolved_at,
            )
        )
    conn.executemany(
        """
        INSERT INTO tickets (
            id, customer_id, category, severity, status, opened_at, resolved_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )


def _seed_reports(conn: sqlite3.Connection, rng: random.Random, count: int = 60) -> int:
    """Insert 60 BI reports (30 Looker, 30 Cognos) with Cognos-to-Looker duplicates.

    Returns the count of Cognos reports linked as duplicates of Looker reports.
    """
    report_topics = [
        "GTN Waterfall Summary",
        "340B Chargeback Exceptions",
        "Medicaid Rebate Accrual",
        "Wholesaler Fee Reconciliation",
        "Commercial Contract Leakage",
        "ERP Journal Posting Status",
        "Net Sales by NDC-11",
        "Gross-to-Net Variance Monthly",
        "Chargeback Aging Detail",
        "Unit Rebate Amount Audit",
        "Direct vs Indirect Sales",
        "Channel Inventory Turns",
        "Contract Price Tier Drift",
        "Credit Memo Backlog",
        "Quarter-End Close Tie-Out",
        "Formulary Rebate Forecast",
        "Customer Rebate Attainment",
        "Medicare Part D Coverage Gap",
        "SP Specialty Pharmacy Volume",
        "Product Launch WAC Monitor",
        "ERP Sync Latency Metrics",
        "SFTP Quarantine Summary",
        "API DLQ Trend Analysis",
        "Hypercare Ticket Burn-Down",
        "UAT Defect Escape Rate",
        "Duplicate Invoice Prevention",
        "Regional Margin Breakdown",
        "Subsidiary FX Impact",
        "Return Goods Credit Audit",
        "Annual Government Pricing Prep",
    ]
    half = count // 2
    base_date = datetime(2026, 6, 1, tzinfo=UTC)
    rows: list[tuple[int, str, str, str, str, int | None]] = []

    # First 30 rows: canonical Looker reports.
    for idx in range(1, half + 1):
        topic = report_topics[(idx - 1) % len(report_topics)]
        last_used = (base_date + timedelta(days=rng.randint(0, 180))).strftime("%Y-%m-%d")
        rows.append(
            (idx, f"{topic} (Looker)", "Looker", rng.choice(PS_OWNERS), last_used, None)
        )

    # Next 30 rows: Cognos reports; first 15 duplicate specific Looker reports.
    duplicate_count = 15
    for offset in range(half):
        report_id = half + offset + 1
        topic = report_topics[offset % len(report_topics)]
        if offset < duplicate_count:
            duplicate_of: int | None = offset + 1
            name = f"Legacy {topic} [Cognos]"
        else:
            duplicate_of = None
            name = f"Cognos Archive - {topic} v{offset}"
        # Cognos reports skew older so 90-day inactivity queries return meaningful hits.
        last_used = (base_date - timedelta(days=rng.randint(15, 240))).strftime("%Y-%m-%d")
        rows.append(
            (report_id, name, "Cognos", rng.choice(PS_OWNERS), last_used, duplicate_of)
        )

    conn.executemany(
        """
        INSERT INTO reports (id, name, platform, owner, last_used, duplicate_of)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    return duplicate_count


def create_database(db_path: Path, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Create and seed the SQLite database deterministically."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    with sqlite3.connect(db_path) as conn:
        _create_schema(conn)
        customer_ids = _seed_customers(conn, rng)
        _seed_implementations(conn, rng, customer_ids, count=40)
        _seed_tickets(conn, rng, customer_ids, count=200)
        cognos_duplicates = _seed_reports(conn, rng, count=60)
        conn.commit()

        counts = {
            "customers": conn.execute("SELECT COUNT(*) FROM customers;").fetchone()[0],
            "implementations": conn.execute("SELECT COUNT(*) FROM implementations;").fetchone()[0],
            "tickets": conn.execute("SELECT COUNT(*) FROM tickets;").fetchone()[0],
            "reports": conn.execute("SELECT COUNT(*) FROM reports;").fetchone()[0],
            "cognos_duplicates": cognos_duplicates,
        }
    return counts


def generate_mock_data(
    docs_dir: Path,
    db_path: Path,
    seed: int = DEFAULT_SEED,
) -> dict[str, object]:
    """Generate both mock markdown documents and the SQLite database."""
    doc_stats = write_markdown_docs(docs_dir)
    db_counts = create_database(db_path, seed=seed)
    return {"docs": doc_stats, "db": db_counts}


def main() -> None:
    """CLI entry point to regenerate NorthStar Rev mock data and print a summary."""
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Generate NorthStar Rev mock data.")
    parser.add_argument("--docs-dir", type=Path, default=repo_root / "data" / "docs")
    parser.add_argument("--db-path", type=Path, default=repo_root / "data" / "ps.db")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    summary = generate_mock_data(args.docs_dir, args.db_path, seed=args.seed)
    doc_stats: list[tuple[str, int]] = summary["docs"]  # type: ignore[assignment]
    db_counts: dict[str, int] = summary["db"]  # type: ignore[assignment]

    word_counts = [words for _, words in doc_stats]
    print(
        f"Generated {len(doc_stats)} markdown docs in {args.docs_dir} "
        f"(words: min={min(word_counts)}, max={max(word_counts)}):"
    )
    for filename, words in doc_stats:
        print(f"  - {filename}: {words} words")

    print(f"\nGenerated SQLite DB at {args.db_path} (seed={args.seed}):")
    for table, count in db_counts.items():
        print(f"  - {table}: {count}")


if __name__ == "__main__":
    main()
