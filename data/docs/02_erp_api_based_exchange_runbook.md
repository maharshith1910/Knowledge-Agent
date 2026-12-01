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
