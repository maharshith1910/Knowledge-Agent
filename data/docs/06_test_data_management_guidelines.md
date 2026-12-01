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
