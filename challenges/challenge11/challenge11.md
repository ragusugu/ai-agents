# Challenge 11 — durable workflows with a human in the loop

Branch `ch11`, based on clean remote-verified `ch10` at `ea60a0e`. Actual supplied PDF page14 verified (same SHA256 as repository reference). [Plan](IMPLEMENTATION_PLAN.md) was saved before application edits. [Break It/failures/learning](NOTES.md); [real-time progress](../../PROGRESS_LOG.md).

## Stage status

Required implementation and acceptance established. Published branch and annotated completion tag both verified at `dc3010274475fb5586111ee527883ddcd8385b4f`; clean tree after publication. All capabilities are reachable in ordinary Desk conversation and native CLI; eight slash commands remain unchanged. No production payment, email sending or authenticated manager identity is claimed.

## Build

- [x] Code-owned LangGraph refund graph: classify -> fetch -> parallel policy/fraud -> exact amount -> auto/human/reject -> mock refund -> draft/critique/revise -> local notification. Judgement nodes use existing raw Bedrock SDK/Kimi; no second autonomous loop.
- [x] Persistent SQLite LangGraph checkpointer with synchronous durability and strict no-pickle deserialization; configuration/source/model/version bound to run.
- [x] Prompt chaining, routing, actual parallel checks (barrier test), evaluator/optimiser with at most2 revisions. Exhausted critique preserves refund receipt and blocks notification.
- [x] Durable approval exits without waiting on stdin. Separate later CLI/chat approve/reject/edit is bound to actual pending request; original human chat message must explicitly match. A model cannot grant approval. Reset/load clears chat permission context; status rebinds the current pending request.
- [x] Transactional mock refund/notification idempotency keys and argument hashes; cumulative remaining-balance guard; safe transient per-step retry/backoff and durable transitions/attempts. Unknown provider usage freezes automatic continuation. Cache input counters count toward token budgets.

Canonical POL-010 requires approval for every amount, so canonical runs always use a human decision. Only an explicitly labelled isolated policy permits the synthetic below500.00 auto branch. Order/customer/amount/currency/recipient are exact inputs; seed currency/recipient are not invented. Local actor labels are simulations, not production identity.

## Done When

- [x] Actual owned worker killed after durable approval checkpoint; new worker accepted later explicit edited approval and completed once. Separate worker exited immediately after committed refund/before graph checkpoint; fresh resume replayed the same receipt and completed with one notification. Repeat resume retained both receipts.
- [x] Ten independent equivalent scripted-judgement runs had identical canonical phase order: classify, fetch, parallel policy/fraud join, compute, approval, refund, draft, critique, notify. Parallel subevent arrival is intentionally unordered. These are real graph/effect executions with scripted choices, not ten paid-model observations.
- [x] Edit600.00 ->450.25 reached matching exact refund and notification; negative/NaN/float/over-ceiling/stale/conflicting/unpersisted decisions rejected.
- [x] CLI and conversational timeline print durable events, attempts, pending decision and receipts for a run.

## Stretch

- [ ] 24-hour escalation (optional, deferred).
- [ ] Changed-prompt checkpoint replay (optional, deferred; current version mismatch fails closed).

## Actual local verification

25 distinct new checks:19 workflow,3 conversation,3 finite-live-allowance guards. Shared62 passed after conversational integration. Unchanged affected suites passed: C10 33, C9 52, C8 18, C7 52, C6 56, C3 completion7/skills13. **318 distinct checks overall**, with targeted changed assertions rerun separately and not added to the total. Configured C10 reference validator passed1 synthetic draft. `pip check`, compilation and whitespace checks passed. Initial audit-label and chat-context defects, plus their targeted fixes, remain in [NOTES](NOTES.md).

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s challenges/challenge11 -p 'test_*.py' -v
.\.venv\Scripts\python.exe -X utf8 challenges/challenge11/demo_process.py
```

Actual process report: [process-20261203T063616Z](evidence/process-20261203T063616Z/report.json). Approval-boundary child exit1 after owned termination; resumed `complete`, amount450.25, effects `[refund, notification]`, same receipt after repeat. Receipt-boundary child explicitly exited73; resumed `complete`, amount600.00, same two once-only mock effects. Zero inference in these process demos.

## Actual Kimi observation

First case safely rejected after3 settled requests/USD0.0318648 because ambiguous eligibility wording conflated a human-review threshold with ineligibility. Original checkpoint/fixture/ledger preserved. Clarified schema and isolated policy; no code override of judgement or canonical policy. Fresh corrected workflow completed with actual Kimi classification/policy/fraud/draft/critique, durable approval, later local human-labelled edit450.25 and exact matching mock/unsent receipts. [Actual workflow state](evidence/kimi-20261203T065123Z/workflow-report.json).

The required Break It experiment then failed on output truncation in batch2; details and coverage limits belong in [NOTES](NOTES.md). Across both fresh cases: **10 settled requests,38037 reported tokens,USD0.29169316**. User authorized Kimi for all remaining tests andUSD100 total new spending. Prior C9/C10 ledgers were never reused. Individual C11 caps remain recorded in the plan. No inference rerun merely to make the Break It failure pass.

## Ordinary Desk conversation

Start `desk` or `desk chat`, then give complete exact inputs, for example:

```text
Start a mock refund of USD25.00 for order MS-10422, customer <exact recorded customer>, and save its local notification for <explicit recipient>. Check the applicable refund policy and wait for approval.
Show the status of refund run <actual run ID>.
Approve this refund
Edit refund amount to 20.25
Reject this refund
Show the timeline of refund run <actual run ID>.
```

Only one of approve/edit/reject applies to a given pending request. Missing order/customer/currency/recipient needs clarification. Canonical eligibility may require evidence not present in the seed. Status binds an actual pending request in this conversation before a decision, including after load. Host workflow results appear as actually produced; no fake streamed text. Actual scripted-stream multi-turn Desk test used real graph/receipts and saved successful status exchanges.

Native equivalent (explicit isolated offline fixture):

```powershell
.\desk.cmd refund start --request 'Please refund this synthetic order' --order-id MS-91001 --customer 'C11 Synthetic Customer' --amount 600.00 --currency INR --recipient local@example.invalid --fixture challenges/challenge11/fixture.json --scripted
.\desk.cmd refund status --run <actual-run-id> --fixture challenges/challenge11/fixture.json --scripted
.\desk.cmd refund decide --run <actual-run-id> --request-id <actual-request-id> --decision edit --amount 450.25 --actor local-simulated-manager --fixture challenges/challenge11/fixture.json --scripted
.\desk.cmd refund resume --run <actual-run-id> --fixture challenges/challenge11/fixture.json --scripted
.\desk.cmd refund timeline --run <actual-run-id>
```

Default native runs use Kimi and canonical read-only order/C5 policy sources. Runtime checkpoints, local notifications and evidence stay ignored; versioned fixture is explicitly synthetic.


### Source-period correction discovered in C12

Actual source dates are2025-07-01through2026-06-30(500orders), not one2025-Q3 quarter. C11 audit prompts incorrectly labelled the entire sourceQ3; preserve those original observations, but withdraw that quarter attribution. Pricing IDs/values and partial coverage remain observed; no current-quarter/policy correctness is inferred. C12 uses explicit `period=seed` for all500historical orders and exact date filters for real quarter requests (2025-Q3 contains127orders). No seed data changed.
