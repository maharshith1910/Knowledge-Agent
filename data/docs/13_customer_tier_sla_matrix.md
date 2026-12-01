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
