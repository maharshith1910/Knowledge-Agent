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
