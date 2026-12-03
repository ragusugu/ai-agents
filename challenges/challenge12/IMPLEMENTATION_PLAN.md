# Challenge 12 implementation plan

Prepared3 December2026 on `ch12` from completed remote-verified `refs/heads/ch11` at `28157a122a0b86ca5d4703c421d96fe11b0466a1` (implementation/tag dc30102), before C12 application edits. Only C12 active. Read supplied PDF's matching searchable page15; source hash verified in C11. [Checklist](challenge12.md), [Break It](NOTES.md), [progress](../../PROGRESS_LOG.md).

## Decisions and research

- Build on existing Desk conversation/native SDK/budget conventions; modules `src/multi_agent/`. No assistant subagents are needed to implement the product's own workers. Eight slash commands unchanged. Native `desk audit` and ordinary `audit_orders` workflow tool execute the same canonical pipeline.
- Official [A2A specification](https://a2a-protocol.org/latest/specification/) and [Python SDK](https://github.com/a2aproject/a2a-python) checked3 December. Pin `a2a-sdk==1.4.0`, spike actual agent-card + SDK server/client interoperability before application integration. Use SDK's actual supported protocol; explicitly record selected version. Pricing auditor must be called over actual loopback HTTP/A2A, never relabel a function call as A2A.
- Lead Kimi proposes bounded batch ranges; code validates exact once-only coverage, batch ceilings and tool restrictions. Pricing, policy, summariser and verifier have distinct prompts, fresh contexts and role-specific read/report capabilities. Workers receive only their assigned source artefact; return closed compact reports, never full transcripts. No refund/write/send tools.
- Host owns immutable file/blackboard manifests and opaque handles; models cannot choose arbitrary paths or endpoint URLs. Loopback A2A only, operator-owned server, fixed advertised card, bounded JSON input/output and authenticated local access. Server startup/cleanup owned by audit context; no exposed network service or hidden third-party service.
- Concurrency ceiling (default3), per-worker request/token/time/output caps and whole-run finite ledger. Partial failure includes failed role/batch/attempt and coverage; never silently treat dropped jobs as success. At most one safe retry on pre-effect transient read/transport failures, counted. Live comparisons have no hidden inference retries.
- Independent verifier samples pricing findings and source lines in a new context, recomputes exact Decimal comparisons and records disagreement. Planted ledger is scoring-only after agent outputs; it never enters lead/worker/verifier prompts.
- Complete same500-order2025-Q3 synthetic corpus in both serial and parallel modes. C11's truncated100-supplied/50-accepted experiment is a preserved failure, not a complete timing baseline. Fresh fair comparison uses same source/prompt/model/output limits and role work, changing scheduler concurrency only; separately report specialist architecture overhead versus one-context baseline where feasible. No invented speedup or expected cost inflation.
- User authorized Kimi exclusively for remaining live validation andUSD100 cumulative new spending. Starting usageUSD0.29169316/10requests. New bounded C12 case reserves at most90requests/USD8/800000reported tokens/64KB request/2048output/1800s overall,60s SDK timeout; actual costs aggregated before further challenges. No old allowance reuse. All data synthetic, read-only; no real payments/email.

## Requirement -> change -> acceptance

| PDF requirement | Implementation | Evidence |
|---|---|---|
| Orchestrator + pricing/policy/summariser | Closed plans, role prompts/capabilities, fresh contexts | Source coverage; role tool denial; no context/transcript sharing |
| Compact structured reports | Strict schemas + bounded manifest artefacts | Bad JSON/extra keys/oversize rejected, hashes checked |
| Parallel + per-worker budget | Bounded executor + request/token/time ledger | Real overlapping workers; maxactive <=configured; exhaustion no further dispatch |
| Shared files/blackboard | Atomic immutable batch/result JSON + opaque IDs | Traversal/changed artifact rejected; provider never selects filesystem path |
| Failure handling | Counted retry or explicit partial report | Crash, timeout, malformed report; coverage/status preserved |
| Independent verifier | Separate fresh prompt/source sample; exact source check | False finding rejected; sampling seed/evidence visible |
| A2A pricing service | Official SDK card/server/client, real loopback HTTP | Actual request/card/error interoperability and cleanup; no function-only claim |
| Timing/tokens comparison | Same complete workload; actual usage by role/batch | Full coverage, seeded10mismatch recall; real wall time and token/cost multiple |
| Ordinary Desk conversation | `audit_orders` through canonical workflow dispatcher | Actual Desk chat with scripted streams + real orchestration; report/status visible |
| Break It prompt perturbation | One-line lead prompt change against same corpus | Record quality/cost/role/step differences, missed finding attribution, unknowns |

## Sequence and publication gate

1. Save this plan/checklist/NOTES, install/pin dependency and spike A2A.
2. Implement source/artefact validation, role model adapter/budget, orchestrator/A2A service, independent verifier, CLI/conversation tool.
3. Focused offline deterministic tests and actual local HTTP/process/conversation demos; run only changed shared checks, preserve prior failures. Run configured validator before completion.
4. Bounded real Kimi complete audit + fair serial/parallel comparison and prompt perturbation; record recall, coverage, actual timing/tokens/cost and source limitations. If speedup/coverage fails, fix only observed cause and retain failed result; no padded/fabricated metrics.
5. Canonical main/NOTES evidence, dependency/compile/diff/secret/scoped-delivery checks; commit/non-force push exact refs/heads/ch12, new completion tag only on established required acceptance, verify remote SHA. Record publication, then create ch13 from fully qualified branch ref and plan first. C13 will need actual human labels for its judge calibration, never invented by the assistant.

Optional handoff/peer-messaging stretches remain deferred unless required work is complete. Public/production A2A authentication and distributed durable queues belong to later security/production stages; local boundaries and limits still apply now.


### Source-period correction discovered in C12

Actual source dates are2025-07-01through2026-06-30(500orders), not one2025-Q3 quarter. C11 audit prompts incorrectly labelled the entire sourceQ3; preserve those original observations, but withdraw that quarter attribution. Pricing IDs/values and partial coverage remain observed; no current-quarter/policy correctness is inferred. C12 uses explicit `period=seed` for all500historical orders and exact date filters for real quarter requests (2025-Q3 contains127orders). No seed data changed.

## Final research/acceptance reconciliation

Actual source is500orders spanning2025-07-01through2026-06-30, not oneQ3. Explicit seed scope and exact quarter filters are implemented. Official SDK1.4usesprotobuf A2A1.0; actual authenticated discovery/SendMessage/cleanup passed.13new tests, shared62and affected refund warning recheck passed; configured validator passed. Worker token cap64000and host relative-quarter guard added/tested after live observations without new paid calls.

Actual Kimi single and multi complete500-order results both10/10planted/0false-positive; original summary failure preserved and only its summary recovered. Audit-phase1.57894x speedup; multi full lifecycle67.971s <single audit phase86.309s. Accepted-work tokens1.12240x. Lead25-order one-line perturbation changed10->20batches; full changed quality/timing unknown. Details belong in main/NOTES, not duplicated transcripts here. C12actual59settled calls/USD2.6406512; cumulative newUSD2.93234436ofUSD100. Final scoped publication review now; C13 remains unstarted until verified ch12 push.
