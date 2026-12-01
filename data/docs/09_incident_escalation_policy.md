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
