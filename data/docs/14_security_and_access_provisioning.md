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
