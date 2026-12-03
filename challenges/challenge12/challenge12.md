# Challenge 12 — multi-agent systems

Branch `ch12` from completed ch11 checkpoint28157a1. [Plan](IMPLEMENTATION_PLAN.md) preceded source edits. [Break It/failures](NOTES.md), [progress/publication receipts](../../PROGRESS_LOG.md).

## Stage status

Required implementation and observed acceptance passed. Ordinary Desk conversation and native CLI share the same pipeline. Runtime artefacts/ledgers stay local and ignored; canonical results below are versioned. No source writes, payments or emails.

## Build

- [x] Kimi lead proposes bounded batch ranges; code enforces exact once-only coverage. Fresh pricing/policy/summariser contexts have distinct prompts and role-scoped read/report tools; no refund/write/send capability.
- [x] Closed compact reports; immutable hash-bound opaque file handles/blackboard. Workers never return full transcripts to the orchestrator.
- [x] Concurrency ceiling3observed; configurable1..8. Each worker <=3requests,64000-byte request,2048output and64000reported/reserved token bound; run90requests/USD8/800000tokens/1800s,SDK60s. Durable global ledger enforces user'sUSD100 ceiling includingC11spend; unknown outcome freezes new dispatch.
- [x] Pre-dispatch connection failure gets one counted local retry; crash/timeout/malformed response produces explicit role/batch partial coverage. No blind provider retry. Source/handle/hash changes stop safely.
- [x] Independent verifier in a fresh context read5original source lines and independently returned their exact discrepancies. Host rechecks every reported price with Decimal; sampling does not prove policy/false-negative completeness.
- [x] Official pinned a2a-sdk1.4.0, actual A2A1.0 AgentCard discovery/SendMessage over authenticated loopback HTTP.10real pricing requests in each full multi audit. Owned socket/server cleanup tested; local in-memory A2A tasks are immediate bounded jobs, not distributed durable production queues.
- [x] Actual complete single/multi comparison, usage by role and honest recovered-baseline timing below.
- [x] Ordinary `audit_orders` workflow and `desk audit`; eight slash commands preserved. Status reads an existing report without inference. Host prevents silently replacing 'last quarter' with historical seed.

## Done When

- [x] Both actual Kimi audits covered500/500historical seed orders and found10/10planted pricing mismatches,0false positives. Planted ledger loaded only after model execution. Multi reported0provable policy violations with explicit missing-fact limitations; policy recall has no human-labelled ground truth.
- [x] Single audit phase86.309411s vs multi54.662835s: **1.57894x speedup**. Multi complete lifecycle67.971375s is faster than single audit phase alone. Timing includes actualSDK/A2A/source/validation work. The original single lifecycle97.517551s included a failed summary; completed via targeted summary recovery6.497369s, so no fabricated clean continuous full-lifecycle serial time is claimed.
- [x] Accepted-work token multiple **1.12240x**: single172009tokens, multi193063tokens, including separate cache-input counters. Lower than 'several times' is the observed result, not padded. Costs: original singleUSD1.1750244(includes failed summary), new summaryUSD0.0411103, multiUSD1.4156142; failed costs remain counted.

## Stretch

- [ ] Live handoff deferred.
- [ ] Peer-messaging experiment deferred.

## Actual verification

13new distinct tests:12audit/guards +1actual Desk conversation. Shared62passed after integration; existing refund conversation's warning-only failure corrected with lazy loading and deprecated-tracing disable, targeted affected test passed (other2unchanged cases passed). Focused source/refactor tests were rerun only when changed. Configured C10 artifact validator passed1local synthetic draft; dependency/compile/diff checks passed.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s challenges/challenge12 -p 'test_*.py' -v
.\.venv\Scripts\python.exe -X utf8 challenges/challenge12/spike_a2a.py
.\.venv\Scripts\python.exe -X utf8 challenges/challenge12/verify_live.py --offline
```

Offline means scripted model choices with real file/SQLite/HTTP/concurrency checks. Actual local500-order single/multi both found10/10, but multi was slower at scripted near-zero inference latency; that was never presented as live speedup. [Offline comparison](evidence/offline-/20261203T071109Z/comparison.json).

Actual Kimi: [original partial baseline](evidence/kimi-/20261203T071221Z/single/report.json), [recovered baseline](evidence/recovery-20261203T071640Z/recovered-single.json), [complete multi](evidence/recovery-20261203T071640Z/multi/report.json), [comparison/lead perturbation](evidence/recovery-20261203T071640Z/comparison.json). Preserve original failure; do not rerun completed500-order work. Across C12:59settled calls/USD2.6406512. C11+C12 cumulative69calls/**USD2.93234436** of authorizedUSD100,0unsettled outcomes.

## Desk conversation

```text
Audit all 500 historical synthetic seed orders for pricing discrepancies and provable policy violations; summarise by customer.
Show the status of audit run <actual run ID>.
Run the single-agent baseline for the historical seed.
Audit orders for 2025-Q3.
```

The complete seed spans2025-07-01through2026-06-30;2025-Q3contains127orders. Current last quarter is not silently substituted. C11's earlierQ3label was withdrawn explicitly in its main/NOTES while preserving original model inputs. Exact seed coverage/finding count, partial status and usage are host-produced output, never animated or invented. Policy/payment/return facts missing from seed remain unknown.

```powershell
.\desk.cmd audit --period seed --mode multi --concurrency 3
.\desk.cmd audit --period seed --mode single
```

These native commands use real Kimi. Use offline verification command above for zero-inference demonstrations. No publication/paid rerun is implied by reading a prior report.
