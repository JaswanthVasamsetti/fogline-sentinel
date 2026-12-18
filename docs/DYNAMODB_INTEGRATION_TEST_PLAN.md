# DynamoDB isolated integration test plan

**Plan only. Actual AWS behavior remains unverified until a separately approved integration test is performed.** This document authorizes no resource creation, access, deployment or cleanup. No AWS operations were performed while preparing it.

## Preflight

- [ ] Obtain explicit approval for the test scope, time window, owner, cost ceiling and cleanup responsibility.
- [ ] Have the authorized operator confirm the intended AWS account, region and exact dedicated test-table identity against the approved inventory. Stop on any mismatch or uncertainty. Never use a production table.
- [ ] Confirm a dedicated test environment and synthetic fixtures. Record the table key schema and ensure the test configuration points only to the approved test table.
- [ ] Obtain independent security review sign-off covering IAM least privilege, encryption, secrets and logging before access is authorized.
- [ ] Estimate request, storage and compute costs for the test window and agree on a spending limit and stop condition.
- [ ] Confirm the operator, evidence location, cleanup approval and a plan for unresolved or interrupted runs. No cleanup of pre-existing resources is included.

## Procedure and evidence

Use a fresh, isolated fixture for each case. In all cases, record the test identifier, UTC times, approved environment identity, expected and observed outcomes, and synthetic record counts and versions. Avoid collecting credentials or real assignment data. The cleanup for every case is to release the test fixture through the approved test-environment cleanup procedure, after recording evidence. Stop and refer ambiguous resources to the owner. Nothing in this plan performs cleanup.

| Case | Setup | Action | Expected result | Evidence | Cleanup |
|---|---|---|---|---|---|
| Assignment and version | Empty test fixture | Assign an asset, then reassign with the returned version | Versions 1 then 2, correct previous assignee, two events and two request results | Responses and matching stored records | Standard fixture cleanup |
| Replay | One successful request | Repeat the same ID and payload; then reuse the ID with different content | Original result on replay, 200; changed content 409; no extra event | Response equality and unchanged record counts | Standard fixture cleanup |
| Concurrent updates | One assignment at a known version | Submit two different requests with that expected version concurrently | One succeeds, the other receives 409; no lost update or partial history | Both outcomes and final version and event records | Standard fixture cleanup |
| Cancellation classification | Isolated client wrapper and test fixture | Exercise conditional, transaction-conflict, capacity and validation cancellation shapes, plus missing reasons | Conditional conflicts resolve against stored state; retryable failures are bounded; permanent or unknown reasons yield 503 | Injected reason category, attempt count and response | Standard fixture cleanup; remove test wrapper |
| Uncertain outcome | Isolated client wrapper and test fixture | Simulate a lost response after a committed write and a timeout before commit | Resolve the original request; reuse identical transaction parameters and token on retry; at most one event | Synthetic request ID, token equality, attempt count and stored result | Standard fixture cleanup; remove test wrapper |
| Ordering and pages | Multiple synthetic events spanning query pages | Read with different limits and equal timestamp fixtures | Deterministic descending timestamp and tie-breaker order; no duplicates or omissions | Ordered event IDs and page boundaries | Standard fixture cleanup |
| Malformed records | Dedicated fixture with deliberately invalid processed-result data | Replay the affected request | Controlled 503, no new event | HTTP status and unchanged counts | Standard fixture cleanup |
| Unavailable service | Isolated client wrapper | Simulate throttling, timeouts and unavailable responses | Bounded retries and 503 when unresolved; no partial writes | Attempt counts, elapsed time and final status | Standard fixture cleanup; remove test wrapper |
| No SQLite fallback | Hosted selection with test fixture unavailable | Request dashboard and assignment with hosted storage failing | 503; no SQLite repository opened or written | Response statuses and test instrumentation showing no SQLite access | Standard fixture cleanup |

Wrapper-induced failures test application handling. They do not establish that DynamoDB produces those failures or cancellation shapes in practice. Record separately which outcomes came from the service and which were simulated.

## Completion

Pass only when the observed outcomes match the cases and the owner confirms cleanup of the dedicated test fixture. Retain the evidence and record any incomplete cases. Service behavior, SDK compatibility and recovery remain unverified until separately approved tests actually run.
