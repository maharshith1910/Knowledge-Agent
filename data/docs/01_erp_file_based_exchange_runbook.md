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
