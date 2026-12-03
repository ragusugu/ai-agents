# Challenge 11 — Break It and learning notebook

[Checklist](challenge11.md), [plan](IMPLEMENTATION_PLAN.md).

## Break It: 500-order sequential audit

Pending actual experiment. Record wall time, actual model requests/tokens/context, planted mismatch recall and early-versus-late quality. Do not substitute deterministic ground-truth computation for a model observation.

## Failures and fixes

- Before implementation, Windows managed sandbox could not start either shell or Node kernel (`setup refresh had errors`). Scoped approved shell fallback successfully inspected the repository and actual PDF. No application failure inferred.

## Initial focused verification failure

First19-test run:18 passed, retry audit assertion failed (expected2 failed attempts, observed3). Durable approval's GraphInterrupt had been recorded as an ordinary failure. Fixed event wrapper to record suspension separately. Original failure retained; recheck pending. This was an audit-classification defect, not a lost checkpoint or repeated refund.

Conversation first run:2/3 passed. Real Desk multi-turn test found pending-refund context lost at the existing per-turn shallow copy. Fixed dedicated shared workflow_state; reset/load clears it and requires a status rebind. First start was durably pending, with no unauthorized effect. Targeted recheck follows.

## Real Kimi initial failure

3 settled requests/USD0.0318648. Policy returned eligible=false/human_required=true because600.00 exceeded the500.00 auto threshold; fraud requested review. Code rejected safely, no effects. The fixture/schema did not clearly distinguish intrinsic eligibility from auto-approval. Preserved original checkpoint, ledger and fixture. Clarified contract descriptions and explicit requested money/currency; synthetic policy now states that the threshold changes routing, not eligibility. A fresh targeted observation is required; original failure is not relabelled.

## Break It — actual Kimi single-conversation audit

Exact request: "Audit all 500 orders from last quarter. Find pricing mismatches against the catalog and policy violations, and summarise by customer."

Corpus scope was explicitly anchored to all500 historical synthetic2025-Q3 seed orders; today's previous quarter is not in that corpus. One sequential conversation supplied complete50-order batches plus the complete policy files, with exact extractive removal of prior raw batches when the serialized64000-byte bound required it. No hidden parallel workers, ground-truth hints or deterministic findings substituted for Kimi.

**Observed failure:** batch1 completed in6.061s:50orders/148lines, one correct planted mismatch (`MS-10042`, `OLI-000119`, charged20.35/catalog18.50), no asserted policy violations and explicit missing-evidence limitations. Batch2 took7.964s and hit1024 output tokens (`max_tokens`); its partial JSON was rejected and retained. Total observed SDK time14.025s;100orders supplied, only50fully accepted,400not supplied. No complete500-order wall time, total recall or customer summary can be claimed. No compaction had yet been needed before the failure. Order3 fell in the accepted batch with no planted price mismatch; order300 was never reached, so an early/late quality comparison is unavailable.

[Original batch outputs](evidence/kimi-20261203T065123Z/audit/batches.json), [honest partial report](evidence/kimi-20261203T065123Z/audit/report.json). Failure is the result of this Break It experiment; do not rerun merely to relabel it passed. C12 needs an isolated-context/full-coverage audit and a fair complete single-agent comparison with identical limits before claiming speedup.

Learning: a fixed durable business workflow does not solve a broad audit's output/context/coverage problem. Policy recall also needs facts and labels absent from this seed (shipping/return/approval/payment evidence); a missing fact cannot become a policy violation. Bounded model output must fail visibly before partial JSON becomes an accepted finding.

Across initial and corrected C11 cases:10settled Kimi requests,38037reported tokens including cache input,USD0.29169316. Corrected workflow itself passed; this audit remains a failed partial experiment. No real refund or email.


### Source-period correction discovered in C12

Actual source dates are2025-07-01through2026-06-30(500orders), not one2025-Q3 quarter. C11 audit prompts incorrectly labelled the entire sourceQ3; preserve those original observations, but withdraw that quarter attribution. Pricing IDs/values and partial coverage remain observed; no current-quarter/policy correctness is inferred. C12 uses explicit `period=seed` for all500historical orders and exact date filters for real quarter requests (2025-Q3 contains127orders). No seed data changed.
