# Winter Hacks — current priorities

1. Preserve the verified local application. The API base is configurable and the HTTP API v2 adapter is locally tested.
2. Rebuild the Lambda ZIP from pinned dependencies on a machine with package-index access. Confirm the artifact and Python 3.12 compatibility before release.
3. Complete the separately reviewed infrastructure template and deployment prerequisites in [DEPLOYMENT.md](DEPLOYMENT.md). No AWS resources have been provisioned.
4. After explicit approval, deploy in `ap-southeast-2`, verify the actual hosted API, persistence and frontend, and capture real AWS usage for the submission video.
5. Retain the synthetic-data disclosures and unvalidated-score limitation. Use [the submission draft](WINTER_HACKS_SUBMISSION.md) for the three-minute recording.

Local checks: 56 backend tests, 9 frontend tests and both production builds passed. Package creation was blocked by PyPI name resolution. Hosted integration and infrastructure validation remain unverified.

The historical plan below records earlier milestones.

---

# FogLine Sentinel — Implementation Plan

This plan covers the 20 requirement groups in `PROJECT_STATUS.md`. Current-state labels are based on inspected files and the evidence recorded there. No AWS resources are authorized by this plan; deployment requires separate explicit user approval after cost/security review.

## Phases, requirements, dependencies, and acceptance

| Phase | Requirements | Current status | Dependencies | Acceptance criteria and tests |
|---|---|---|---|---|
| 0. Local baseline and demo framing | 1, 2, 8, 20 | Local project and demo framing exist; status/reporting needs ongoing maintenance. | None | Clean local setup documented; synthetic scope and non-operational purpose visible; backend tests and frontend build run from documented commands. |
| 1. Source/mode verification | 11, 13, 14 | Synthetic and fallback verified locally; user reported successful Windows application model estimates on 2026-12-18. | Phase 0 | Test actual local HTTP adapter for synthetic, mocked live success, and mocked provider failure. Synthetic mode makes zero network calls. Live success uses Open-Meteo provenance; fallback carries attempted-provider status, source timestamps and quality flags. Separate manual smoke check records whether real DNS/network works; never make tests depend on internet. |
| 2. Data validation and scoring semantics | 14, 15, 16 | Demo humidity mapping and component provenance implemented. 21 backend tests and frontend build passed on 2026-12-18. Domain calibration remains open. | Phase 1 | Review the per-asset mapping and fallback policy in PROJECT_STATUS.md. Test units, bounds, stale/missing/partial values, category boundaries, component provenance and no silent zero substitution. Obtain domain review before claiming operational interpretation. |
| 3. Dashboard and asset presentation | 9, 10, 17, 20 | Source and component labels and quality disclosure implemented. Seven frontend tests passed, including jsdom interactions. Browser access timed out. Map remains illustrative. | Phase 0; phase 1 provenance contract | Verify real-browser interactions, console, network and responsive layouts. Extend worklist selection tests. Clearly distinguish schematic map from geographic GIS and keep coordinates synthetic until approved surveyed inputs exist. |
| 4. Alerts, assignments, maintenance, event history | 18, 19 | Local SQLite assignment persistence and immutable events implemented. Alert lifecycle and durable maintenance records remain pending. | Phase 2 score semantics; phase 3 user flows | Define alert lifecycle and event schema. Add validation/authorization rules, assignment status/assignee, timestamps and auditable maintenance records. Add tests for event ordering, duplicate/reassignment behavior, invalid IDs, and persistence/restart behavior. Clearly mark demo records until real data is authorized. |
| 5. Backend/API production readiness | 4, 5 | Lambda-compatible handler exists; API Gateway is absent. | Phases 1–4 contract stabilization | Package Lambda entrypoint; define API Gateway routes, CORS, request/response schema and error handling. Add handler contract tests and security checks. No public endpoint until authentication/authorization and threat review are approved. |
| 6. Persistence and frontend hosting | 6, 7 | SQLite local persistence implemented. DynamoDB and S3 deployment absent. | Phase 5 API/data design; phase 8 approval | Design DynamoDB partition/sort keys, TTL/retention, point-in-time recovery, encryption, and least-privilege roles. Define private S3 origin + CloudFront access pattern, TLS, cache invalidation, and rollback. Test migrations/schema compatibility locally before provisioning. |
| 7. Security, observability, resilience | 4–7, 14, 18–19 | Not implemented for AWS. | Phases 5–6; explicit deployment approval | Threat model and least privilege; no secrets in source; validate/sanitize input; rate-limit external provider calls; bounded timeouts/retries; structured logs without sensitive data; metrics/alarms for errors, latency, stale data and provider failure. Test provider outage and recovery. |
| 8. Cost review, backups, recovery, deployment and rollback | 4–7, 20 | No AWS resources deployed; cost/resilience plan remains. | Phases 5–7 and separate explicit user approval | Estimate per-service cost under expected traffic and retention; identify always-on/request/storage/egress costs and alarms/budgets. Document DynamoDB backups/restore drill, S3 versioning/retention, recovery objectives, rollback artifact/version and teardown. Present architecture, security, cost and blast radius for user review before provisioning. |

## Requirement-by-requirement acceptance checklist

1. **Purpose/user:** coordinator can explain why ranked inspections are surfaced; documentation avoids presenting the heuristic as outage prediction.
2. **Region:** Northern India demo region is identified; every coordinate has provenance and is marked illustrative until survey data is authorized.
3. **Frontend stack:** React/Vite/TypeScript remains; production build and UI tests pass.
4. **Lambda backend:** pure business functions are separated from AWS adapter details; Lambda event contract tests pass.
5. **API Gateway:** documented resource/method/auth/CORS contract and integration tests; authenticated access before exposure.
6. **DynamoDB:** persistent assignments/history survive restart; conditional writes and query patterns tested; backup/restore validated.
7. **S3 hosting:** build artifact uploads to appropriately private origin; TLS, cache policy and rollback verified.
8. **Local first:** local run and tests need no AWS credentials, cloud account or chargeable service.
9. **Dashboard:** current readings/source state, key risk indicators, alerts and history display loading/error/stale conditions.
10. **Asset map/details:** selected point and detail panel agree; map scale/source caveat is clear; no fabricated survey accuracy.
11. **Live weather:** real provider success is checked separately from mocked tests; model timestamp, units and model provenance are retained; outage falls back explicitly.
12. **Air quality:** select a supported provider and review access/terms; until then, show unavailable live data and label any scenario PM2.5 synthetic.
13. **Scenarios:** normal/elevated/unavailable are deterministic, reproducible under fixed inputs, and never labeled live.
14. **Provenance/quality:** source, model/observation timestamp, retrieval timestamp, units, partial/missing/stale/fallback flags are tested end-to-end.
15. **Risk formula:** every factor is 0–100, weights sum to 1, explanation contributions reproduce total; score mapping from environmental data requires domain validation.
16. **Categories:** boundary tests preserve Low 0–24.99, Medium 25–49.99, High 50–74.99, Critical 75–100.
17. **Worklist/explanations:** rank order matches scores and each explanation lists factor/weight/contribution.
18. **Alerts/history:** alert lifecycle and durable event history are defined; ordering, acknowledgement, and persistence behavior tested.
19. **Assignment/maintenance:** records are validated, auditable, persist as designed, and synthetic/demo data remains clearly marked.
20. **Responsive/cost-aware demonstration:** supported screen widths tested; service sizes/traffic/retention are costed before deployment and no resource is provisioned without approval.

## AWS deployment architecture (planned only)

When local behavior is accepted and deployment is separately approved: S3-hosted static React build (prefer a private bucket behind CloudFront), API Gateway HTTPS endpoints, Python Lambda functions, and DynamoDB for durable assignments/history. Open-Meteo calls remain server-side. Use scoped IAM roles, encryption, input validation, bounded timeouts, request throttling, and no credentials in frontend code. This is a design direction, not a deployed architecture.

### Security review gates

- Threat model and data classification; minimize stored user/asset data.
- Authentication and authorization model for coordinators; API Gateway protection, CORS allowlist, throttling, and input validation.
- Least-privilege Lambda/DynamoDB/S3 roles; encryption in transit and at rest; secrets managed outside source; logs redacted.
- Public access blocks for S3 origin; only intended CloudFront access; dependency and artifact review.
- Explicit review of provider terms, rate limits, availability, and data quality; no uncontrolled retry loops.

### Cost, monitoring, backup, recovery, rollback

- Estimate API request volume, Lambda duration, API Gateway requests, DynamoDB read/write/storage/backup, S3 storage/requests, CloudFront transfer, and logs. Compare pay-per-request and provisioned options against observed workload. Set billing alarms/budgets before deployment.
- Monitor API 4xx/5xx and latency, Lambda errors/throttles/duration, DynamoDB throttles, provider failure/stale-data rates, and frontend delivery errors. Avoid logging personal data or secrets.
- Define retention and recovery objectives. Enable appropriate DynamoDB point-in-time recovery/on-demand backups and test restoration. Consider S3 versioning for deploy artifacts and lifecycle expiration for old versions/logs.
- Roll back by restoring the previous immutable frontend artifact and Lambda version/configuration; preserve compatible DynamoDB schema. Document rollback criteria and verify smoke tests.
- Document teardown for all resources. Creating, deploying, modifying, or deleting cloud resources requires explicit user approval after explaining costs and security impact.

## Current next task

Verify phase 3 in a reachable browser. The latest user-reported local dashboard request returned Open-Meteo model estimates. Local jsdom tests passed; earlier real browser access timed out. Domain review of the unvalidated phase 2 mapping remains open.

The user reports standalone Python 3.11.9 and the latest local live dashboard request succeeded. The cause of earlier failures remains unverified. Preserve explicit fallback and the existing risk mapping.

The Vite proxy and local adapter paths were confirmed in source. Previously verified automated checks passed 21 backend and 7 frontend tests plus the production build. Provider mocks cover code paths. Live-provider evidence comes from the reported local request. Hosted persistence, security review, monitoring and deployment remain outstanding.

### SQLite milestone

The local SQLite adapter and storage-neutral contract are implemented. Schema version 1 supports current assignments, immutable events and processed request results. Writes are transactional and support request deduplication and optional version conflicts. The frontend sends request IDs and expected versions. No DynamoDB adapter or AWS deployment was added.

The complete backend suite passed 26 tests, frontend tests passed 9, and the production build passed. Provider tests are mocked. Next, review retention, backup and recovery procedures and the hosted persistence contract before any separately approved deployment.

### Reported local backup acceptance

The user reports successful SQLite integrity checks and matching table counts for the backup and separate restore-check copy. Manual local restart acceptance is verified. The backend was stopped and restarted, and `GET /api/dashboard?mode=synthetic&scenario=normal` returned `FLS-NI-001` — Yamuna Crossing 132 kV, assignee `Persistence Acceptance Demo`, version `1`, with the original event `91a2aa1d-870a-41ca-8896-abe3be8ead3b` and request ID `eda9eb1f-9079-40cb-9720-45e3daf3a724`. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for the repeatable local procedure.

The automated disposable SQLite recovery test now checks complete stored rows, integrity, schema and restored request deduplication. The complete backend suite passed 27 tests. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for the test command and local recovery procedure.

Local restart persistence is accepted. Disk-failure, corrupted-database, off-device and hosted recovery remain unverified. No AWS deployment is authorized.

### Local backup policy

The proposed daily and weekly retention and separate-file recovery exercise are documented in [BACKUP_RESTORE.md](BACKUP_RESTORE.md). Next, assign an operator, establish a backup schedule and independently retained copies, then time a recovery exercise against the proposed 24-hour RPO and 4-hour RTO. These targets remain unverified. Any cleanup or live cutover needs separate approval.

### Controlled recovery exercise

The disposable exercise now reports elapsed time and snapshot age and verifies restored records, immutable events and request replay. The targeted suite passed 2 tests and the complete backend suite passed 28. Next, establish an operator-led exercise with retained backups and service recovery timing. RPO and RTO targets remain unverified.

## Hosted persistence specification

This is a design for a future implementation. No hosted adapter or deployment is approved by this specification.

### Contract and selection

Keep `AssignmentRepository.assign(asset_id, assignee, request_id, expected_version=None)`, `current()` and `events(limit=20)` unchanged. Return the existing result dictionary and duplicate boolean, current rows ordered by asset ID, and the most recent events. Preserve `AssignmentConflict` and `StorageUnavailable` and the existing API response fields and status codes.

Keep SQLite as the local default. Add an explicit repository selection to `get_repository()` for hosted use. Unknown or incomplete selections fail with storage unavailable. A hosted failure must never select SQLite. Pagination can remain internal to the adapter, with no API extension required for this milestone.

### Table layout

Use a single table with string partition key `PK` and sort key `SK`.

| Record | PK | SK | Attributes |
|---|---|---|---|
| Current assignment | `ASSIGNMENTS` | `ASSET#<asset_id>` | asset_id, assignee, numeric version, created_at, updated_at |
| Event | `EVENTS` | `<UTC timestamp>#<asset_id>#<padded version>#<event_id>` | complete original event record |
| Request result | `REQUEST#<request_id>` | `RESULT` | canonical payload, complete original result |

Use the SQLite payload representation of asset ID, assignee and expected version, including null. Preserve all result fields, including previous_assignee, event_id, request_id and simulated. Request records have no automatic expiry for the initial demonstration. Use fixed-width UTC microseconds and a fixed-width zero-padded numeric version in event keys. Preserve original timestamps in the record itself.

The shared assignment and event partitions simplify a small demonstration. Reassess partition distribution and item growth for larger workloads.

### Writes and retries

1. Read the request result consistently. Return its original result for identical content or raise a request conflict for different content.
2. Read the current assignment consistently. Treat absence as version zero. Check any expected version.
3. Build the next result with a generated event ID, UTC timestamp, previous assignee and incremented version. Use one transaction for the current assignment, event and request result. Condition the current write on the previously read version or absence, and condition both inserts on absence.
4. On a conditional conflict, reread the request result first. Resolve a duplicate or conflicting reuse before checking the current version. Return a version conflict for an obsolete explicit version. For an omitted version, retry against the new current record within a bounded budget.
5. On an uncertain transaction outcome, reread the request result consistently. Retry the identical transaction with the same transaction token while valid, or resolve the request before constructing a new transaction. Never regenerate the request ID. If still uncertain after bounded retries, report storage unavailable so the client can retry with the same ID.

Respect DynamoDB transaction and item size limits. A transaction may contain up to 100 actions and 4 MB, and an item may be at most 400 KB. The proposed transaction uses three distinct items. Classify storage failures and exhausted transient retries as `StorageUnavailable` (503). Map content or version conflicts to `AssignmentConflict` (409); retain existing validation errors (400), new writes (201) and duplicate results (200).

### Reads and ordering

Use consistent table reads for request and current records. Query assignments in ascending asset key order and consume all pages. Query events in descending key order, continuing through pages until the requested limit or end of results. The timestamp, asset ID, numeric version and event ID provide deterministic tie-breakers matching the SQLite ordering. Ordering is by recorded time and does not guarantee global commit order across concurrent writers. Separate dashboard reads and paginated queries are not a single snapshot.

### Contract and acceptance tests

- Run shared repository contract tests against temporary SQLite and an offline DynamoDB test double. Check empty reads, assignment and reassignment, version increments, original timestamps, full result fields and current dashboard assignee.
- Check identical retries, conflicting request reuse, stale versions, concurrent conditional conflicts, transaction failure without partial writes, uncertain outcomes and retry exhaustion.
- Check stable ordering with equal timestamps and multiple query pages, including limits spanning pages. Verify event inserts cannot replace existing events.
- Verify explicit configuration selection, no SQLite fallback on hosted errors, and the existing API status and response contracts. Offline tests must require no credentials or network.
- Before declaring hosted verification, obtain separate approval for an isolated DynamoDB integration environment. Exercise concurrent transactions, consistent reads, pagination, retries, restart and backup restoration there. Mock results do not establish hosted behavior.

### Data transition and deployment gates

The first hosted demonstration may start with a fresh synthetic dataset. Do not import SQLite automatically. A later migration requires an explicit decision, a consistent snapshot, preservation of assignments, events, versions, request IDs, payloads and original timestamps, and full record reconciliation before cutover. Pause writes or plan reconciliation for writes during migration. Preserve the original database and account for hosted writes before any rollback.

Before deployment, complete the separately required security review, operational ownership and cost review. Define backup retention and recovery targets, test restoration in isolation, and monitor storage failures, conflicts, latency, capacity and backup completion. Estimate transaction and read consumption, storage, backup, Lambda, API, monitoring and hosting costs from expected traffic and retention. Deployment and any resource creation require separate approval.

### Implementation acceptance criteria

- Specify `FOGLINE_STORAGE` as `sqlite` by default or `dynamodb` explicitly, with a required table name for the latter. Tests demonstrate that hosted selection and failures never open SQLite.
- Test request lookup again before returning a version conflict if another invocation may have committed the same request. For a timed-out transaction, retain the exact transaction parameters and token for any retry within the token validity window. Recheck the request result before rebuilding a transaction.
- Bound retries by both attempts and elapsed time. Proposed initial budget is three attempts within the request deadline, with jitter between transient retries. Finalize SDK timeout and retry settings before implementation so SDK retries cannot exceed that deadline.
- Test equal timestamps, version ordering, multi-page reads, duplicate races, stale expected versions, transient failures and unknown transaction outcomes. Assert no partial writes and exact response equality on replay.
- Run the shared contract against temporary SQLite and the offline test double. Verify 201, 200, 400, 409 and 503 at the handler boundary. Isolated hosted tests and a separately approved restore exercise are required before any hosted verification claim.

Open decisions include the final retry deadline, capacity and retention assumptions, whether a later workload needs partitioned feeds, and whether a future migration is required. The initial fresh dataset must be identified as separate from local data.

### Offline adapter implementation

The adapter and offline contract tests are implemented. `FOGLINE_STORAGE` defaults to `sqlite`; select `dynamodb` explicitly with `FOGLINE_DYNAMODB_TABLE` configured. The hosted runtime must supply boto3 and botocore. Local SQLite use does not import them.

`FOGLINE_STORAGE_ATTEMPTS` defaults to 3 (1–10) and `FOGLINE_STORAGE_RETRY_SECONDS` defaults to 2 (greater than 0, at most 30). The retry budget is checked between calls. SDK connection and read timeouts are each at most one second, with SDK retries disabled. The budget is not a hard wall-clock deadline for an in-flight call or the final result lookup.

The shared contract and client-double tests cover version conflicts, forced concurrent reassignment, request replay, uncertain outcomes, transaction construction, pagination, equal timestamps, API responses and explicit selection. `python -B -m unittest discover -s backend\tests -p test_repository_contract.py -v` passed 14 tests; `python -B -m unittest discover -s backend\tests -v` passed 42.

Next, obtain separate approval for an isolated DynamoDB integration exercise. Verify actual transaction cancellation and timeout behavior, pagination, SDK compatibility, capacity and backup restoration before declaring hosted readiness. No resources were created or tested for this milestone.

### Reliability patch

The adapter reads the SDK-shaped top-level `CancellationReasons` list in transaction item order. Conditional failures on the assignment or request trigger a fresh lookup; event collisions and validation failures stop retries. Transaction conflicts and capacity-related cancellations can retry. Missing, unrecognized or incomplete reasons stop retries after checking the stored request result when time remains. Uncertain transport outcomes retain the original transaction token and parameters.

Processed-request payloads and results are validated before replay. Invalid stored data maps to storage unavailable. The retry clock is checked before every assignment read and transaction attempt. SDK connection and read timeouts use the smaller of 0.5 seconds and one third of the configured retry budget. Synchronous calls can overrun the remaining budget and cannot be forcibly interrupted by these checks.

The targeted offline suite passed 19 tests and the full backend suite passed 47. Tests cover cancellation categories, service retry token preservation, malformed records and HTTP 503, and elapsed-time boundaries with an injected clock. The SDK was not installed locally; validate the modeled exception fields and actual service behavior in a separately approved integration exercise.
