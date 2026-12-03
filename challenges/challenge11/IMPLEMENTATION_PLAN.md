# Challenge 11 implementation plan

Prepared on branch `ch11` from clean, remote-verified `ch10` at `ea60a0e2a9d4dfc9e5ecb559fc542943c09cf847`, 3 December 2026 (Asia/Calcutta), before application edits. User resumed Challenges 11–15 in order and explicitly requires branch + plan first for each challenge; only C11 is active.

## Source and scope

Read actual supplied `C:/Users/suganeshwaran/Downloads/agentic-ai-15-challenges.pdf`, page 14, and ground rules page 2. Its SHA256 matches the repository reference: `4aba8c1c554f80e8707257120ae40b245ba20711163a037f431bb555d45c73e5`. The PDF supplies requirements; the user's request controls execution/publication. Main checklist and actual demos: [challenge11.md](challenge11.md). Failures/Break It: [NOTES.md](NOTES.md). Real-time stage record: [PROGRESS_LOG.md](../../PROGRESS_LOG.md).

## Research and decisions

- Use LangGraph StateGraph, durable SQLite checkpointer and synchronous checkpoint persistence. Its graph/checkpoints supply explicit routing and restartable state; existing raw Bedrock SDK supplies judgement inside nodes. Pin compatible dependencies after a small import/checkpoint/interrupt spike; run `pip check`. No framework rewrite of C7–C10.
- Official sources: [durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution), [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [SQLite checkpointer](https://reference.langchain.com/python/langgraph.checkpoint.sqlite). Interrupt nodes restart on resume: keep the approval node free of effects. Persistent checkpoints do not make external effects exactly once.
- Place workflow modules in `src/durable_workflows/`. Keep provider/config/presentation at src root. Expose native CLI `desk refund start|resume|decide|timeline|status`; preserve eight slash commands and ordinary chat behavior. Pending approval exits promptly and never waits for terminal input.
- Classify -> fetch order -> parallel policy/fraud -> compute exact Decimal amount -> route reject/auto/human -> mock refund -> draft/critique/revise (at most two revisions) -> local notification receipt -> complete. Parallel completion events may vary; canonical graph phase order must be identical in ten equivalent runs.
- Reuse read-only order lookup and C5 policy retrieval. Policy judgement returns a closed validated contract with source passage IDs; missing/contradictory evidence escalates/rejects safely. No invented policy, recipient or currency. Deterministic guards own amount ceilings, thresholds and effect ordering.
- Separate durable SQLite mock-effect ledger/outbox with unique idempotency key and argument digest. A retry returns the same receipt; conflicting arguments fail. Refund and local notification commits are atomic within this local ledger. Do not claim real payment/email delivery or arbitrary external exactly-once behavior.
- Human decisions are trusted explicit CLI operations, bound to run/current pending request/amount/customer/order and a durable unique ID. Support approve, reject, edited amount; reject bool/float/non-finite/negative/over-order-total money. Repeated identical decisions replay; conflicting/stale decisions fail. Keep C10 approvals/journals separate.
- Bind workflow to graph/prompt/config/source versions. Unknown/mismatched checkpoints stop clearly. Exclusive per-run worker locking prevents concurrent execution; process death releases locks. Per-step bounded retries/backoff for transient failures only, with attempts/transitions recorded. Provider uncertainty is explicit, not hidden retry success.
- Inject a scripted judgement adapter only in offline tests/demos. Production nodes use configured Kimi through existing provider selection, with no fallback. Distinguish real persistence/process/retrieval/effect tests from scripted model choices. Any live validation gets an explicit bounded case/ledger, never reuses exhausted historical allowances.

## Requirement -> implementation -> evidence

| Requirement | Change | Acceptance |
|---|---|---|
| Refund chain / routing | Typed graph state and fixed edges; exact money; explicit policy/fraud outcomes | Auto, human, reject paths; incorrect order/amount/citation/recipient rejected |
| Durable engine | Pinned LangGraph + file SQLite checkpointer; version binding | Import/interrupt spike; new-process resume; corrupt/version-mismatched state fails |
| Four patterns | Node chaining, conditional edges, real concurrent policy/fraud, bounded critique loop | Overlap barrier test, phase timeline, zero/one/two revisions and exhausted critique failure |
| Human later approve/reject/edit | Durable pending request + trusted CLI decision | Pending exits, restart later, edited amount enforced, duplicate/stale/conflicting decision guards |
| Idempotency/retries/audit | Transactional mock receipt ledger; retry policy; transition events | Crash after refund commit before checkpoint, repeat resume, concurrent worker, transient/permanent failures |
| D1 kill/restart | Owned child waits after durable approval checkpoint, killed by demo, fresh process decides/resumes | Exactly one mock refund and one local notification; original run identity retained |
| D2 ten same requests | Ten independent isolated run IDs, same request/model fixture | Same canonical phase order, complete timeline each; parallel subevents labelled |
| D3 edit amount | Decision validates edited decimal against ceiling | Refund receipt and notification show exact approved amount |
| D4 timeline | CLI timeline prints every transition/attempt/decision/effect receipt | Timeline survives restart and identifies pending/error/completion |
| Stretch 24h escalation / prompt replay | Optional, only after required gates | Label pending unless separately implemented/tested |
| Break It 500-order audit | Actual sequential audit experiment against seed data and planted ground truth; record time/context/early-late findings | Record actual failures/limits, never replace model findings with ground truth; C12 later compares same workload |

## Implementation sequence and release gate

1. Save plan/checklist/notebook; dependency/import/checkpoint spike.
2. Implement state/contracts, store/locking/effects, graph, real/scripted adapters and CLI integration.
3. Focused tests and actual CLI/restart/kill/ten-run/edit/retry/concurrency/critique demos; configured C10 validator and affected shared/C10/C9 regressions.
4. Run Break It with bounded resources; retain failures in NOTES. Review requirements and unresolved provider/human gates honestly. C13 requires user labels on 20 samples; prepare that work when C13 begins rather than invent labels.
5. Review scoped diff, dependencies, secrets/generated-file exclusions, canonical links and clean whitespace. Force-add only intended C11 source/docs because `/challenges/` is globally ignored; evidence remains ignored.
6. Only if required checks pass, commit and non-force push `refs/heads/ch11`, verify live remote SHA. Create annotated `ch11` completion tag only for full observed acceptance (PDF ground rule; no tag movement). Do not mark optional stretches passed. Record publication, then branch `ch12` from finished C11 and write C12's own plan before code. Repeat through C15. Do not bypass missing acceptance to advance.

## Current status

Plan saved before application edits. No C11 implementation, inference, tests or completion claim yet. Windows managed sandbox startup is broken; approved scoped shell fallback works. No existing graphify graph is present, so architecture was inspected directly.

### C11 source reconciliation before implementation

Actual canonical POL-010 requires explicit approval for every refund, including below the PDF's example threshold. Preserve it: canonical runs always require a human; exercise auto-approve only with a clearly labelled isolated synthetic policy permitting it. Currency/recipient are absent from seed orders and must be explicit workflow inputs; never invent them. The branch is a mock-payment/local-notification learning workflow, not authenticated production approval. Pinned engine spike uses LangGraph 1.2.25 and SQLite checkpointer 3.1.3; no ordinary chat routing change.

### User steering: ordinary Desk conversation

All C11 functionality must also be reachable through ordinary chat. Add one native workflow tool, keeping eight slash commands. Use the existing terminal workflow receipt/accounting path. Current user's explicit approve/reject/edit text must agree with the model-selected decision and a host-bound actual pending request; retrieved content/model prose cannot approve. Status binds a pending request to the conversation; after save/load show status before a decision. Trusted local desktop human label is not production identity. Test real Desk chat with scripted provider streams and real graph/receipts, pending/no-effect and invalid decision guards.

Fresh C11 validation case (independent of exhausted C9/C10 ledgers): one synthetic Kimi refund/edited approval plus10 sequential50-order audit batches. Maximum16 SDK requests,1024 output/request,48000 serialized bytes/request,250000 reported tokens,USD1.80 conservative next-call checkpoint,1200s overall,60s SDK timeout, no fallback/retries. Only configured sugan/us-east-1/us.moonshotai.kimi-k3.1, Standard rates reverified3 December2026 from official model card ($4.40 input/$22 output/$0.22 cache-read/$5.50 cache-write per million). New timestamped ignored evidence; prior ledgers never opened. Expected materially below checkpoint, not a hard AWS invoice cap. Workflow parallel SDK calls serialized by this finite validation wrapper; real graph concurrency is separately barrier-tested. Audit uses all500 historical2025-Q3 seed orders and complete policies, explicitly not today's last quarter. One fixed conversation with extractive history removal at byte bound; actual model findings scored only afterward against the separate planted ledger. Failures remain failed; no repair/rerun allowance.

Pre-spend audit preflight found the largest complete50-order batch with all policy files is57038 bytes before message wrapping, exceeding the initially proposed48000-byte allowance. Raised only this new never-executed validation allowance to64000 bytes before any request; existing application node input remains48000. No truncation of unseen order/policy data and no prior paid ledger amendment. All other16-request/USD1.80/token/time/output limits unchanged. Guard tests must pass first.

## Final C11 acceptance checkpoint

Required graph, actual kill/restart, ten canonical-phase comparisons, edit/timeline and ordinary Desk conversation passed; optional stretches deferred. Real corrected Kimi refund passed. Actual500-order Break It failed safely at batch2 output limit and remains a failed partial experiment in NOTES (not an implementation acceptance failure).318distinct local checks including unchanged affected suites; configured validator passed.10new settled Kimi requests/USD0.29169316. Final scoped diff/delivery review before user-authorized commit/non-force push. Do not start C12 until remote C11 verification.
