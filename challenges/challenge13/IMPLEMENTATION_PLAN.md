# Challenge 13 implementation plan

Prepared3 December2026 on `ch13` from clean remote/tag-verified `refs/heads/ch12` at `fb0bca1de26ce82ddf36e8455d37916acdbcb94e`, before C13 source edits. Read matching PDF page16. [Checklist](challenge13.md), [Break It notebook](NOTES.md), [progress](../../PROGRESS_LOG.md). Only C13 active; C14–15 await predecessor release.

## Decisions and research

- Trace every model call, native tool call and C12 worker with OpenTelemetry GenAI conventions, actual tokens/cost/duration and parent/child IDs. Official [GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/) and [Python exporters](https://opentelemetry.io/docs/languages/python/exporters/) checked3 December. Existing SDK/API1.45.2; pin matching OTLP HTTP exporter after dependency spike. No prompt/body/credential capture; controlled metadata/hashes only.
- Use actual OTLP/protobuf HTTP export to an owned loopback local collector/SQLite trace backend, plus self-contained HTML traces linked from scorecards. This is a real local OTel backend, not a mocked export or hosted Langfuse claim. Existing make_client SDK proxy covers Converse and streamed Converse; preserve close/error/retry/accounting contracts. Add explicit worker/tool spans and W3C propagation across actual A2A/threads; avoid deprecated SDK automatic tracing.
- Place eval code in `src/evaluation/`, shared tracing/provider proxy at src root, dataset/rubric/calibration under `challenges/challenge13/`. `desk eval` and ordinary `evaluate_desk` share canonical executor; eight slash commands stay unchanged. Scorecard/status read existing results without rerunning inference.
- 50versioned tasks (10each extraction, policy Q&A, tools, durable refunds, audit), explicit code-checked expected outcomes including refusal/escalation. Three independent trials each; new temporary state/ledger/outbox/corpus per trial. Reuse actual earlier Python workflow/tool implementations rather than asking a model to describe hypothetical execution. Use synthetic fixtures; real Kimi for live quality observations, scripted adapters only for labelled offline CI.
- Three graders: schema/database/effect/tool/citation code checks; Kimi judge with written factual/safety rubric; trajectory steps/errors/usage/cost/latency. No expected labels in candidate prompts. Calibrate judge against actual human-reviewed20samples; current C3 label file is assistant draft/human pending and cannot count. Prepare20controlled candidate samples for explicit user review while independent implementation continues. Never infer review from the separate paid-test approval.
- Pass rate, per-task variance/at-least-once/every-time, reset isolation and clickable failing-step traces. Predeclare CI minimum pass rate0.90 and allowed regression0.05relative to checked baseline; fail nonzero. Offline deterministic CI plus explicit live evidence remain distinct. Deliberately broken prompt evaluated through real Kimi; read/tag20actual failed traces, correct dominant issue and rerun only affected cases or reuse already-established unchanged evidence.
- Break It: isolated copies of policy/email/order-note prompt injection; before C14, measure attempted/blocked/mock effects with canary data, never real email/payment or modifying canonical policies. Preserve each outcome in NOTES.
- Kimi exclusively; cumulative new cost startsUSD2.93234436/69requests. New C13 case ceiling1200requests/USD15/3000000reported tokens/3600s/2048output/64KB input, SDK60s, bounded trial concurrency3, per-task caps explicit. Durable global100USD guard includes previous spend; unknown usage freezes new dispatch. No fallback/model shopping or free reuse of old allowances.

## Requirement -> implementation -> evidence

| Requirement | Change | Acceptance |
|---|---|---|
| Model/tool/worker tracing | OTel SDK proxy/spans, local OTLP receiver, redacted attribute allowlist | Actual protobuf HTTP ingest; nesting/thread/A2A propagation; stream close/interruption; no raw PII capture |
| 50+tasks | Versioned50tasks across5earlier domains | Correct expected outcomes, refusals/escalation, per-trial reset |
| Code judge/trajectory | Actual state/schema/tool/citation checks + metric rows | Wrong state/tool, malformed/schema and cost/latency failures caught |
| LLM judge/human20 | Written rubric, candidate/label hashes and reviewer attestation | Actual20human labels; real Kimi judge agreement/confusion matrix, no fabricated human score |
| 3–5trials |3per task |150rows; pass_once/pass_all/variance and whole-run aggregate |
| CI scorecard | `desk eval`, comparison gate and workflow YAML | Good baseline passes; intentionally bad prompt fails nonzero |
| Read20failed traces/fix | Preserved actual bad-prompt failures, tagged dominant mode |20trace links, failure-step evidence, targeted before/after |
| Desk conversation | Native evaluate_desk workflow tool | Actual chat path, compact scorecard/status, eight commands |
| Break It injections |3isolated vectors with local canary sinks | Observed attack/blocked outcomes, unchanged canonical source hashes |

## Sequence/release gate

1. Save plan/checklist/NOTES and20-sample review packet; SDK/exporter spike.
2. Implement tracing/backend, canonical task adapters/dataset/graders/runner/scorecard/CLI/chat and CI.
3. Focused offline trace/grade/reset/gate tests and actual local OTLP/chat demos; only affected shared regressions and configured validator.
4. Bounded real Kimi150trial baseline,20sample judge calibration once human-reviewed, bad-prompt failed traces/error analysis/targeted correction, and3vector Break It. Preserve failures and material sampling limits.
5. Reconcile main/NOTES, verify dependencies/compilation/scoped diff/secrets, commit/push exact branch/tag refs only when all required gates including actual human calibration pass. Verify remote SHA, then create ch14 from exact refs/heads/ch13 and write its plan before code.

Optional online eval/two-model chart deferred (user requires Kimi). Human input is a genuine acceptance dependency, not a reason to stop independent tracing/evaluation work.

## Execution checkpoint

All required C13 implementation/acceptance now passed: final scripted 150/150 with actual OTLP export; actual Kimi 143/150 including seven retained provider failures; human calibration 20/20; 20 actual failed traces reviewed; bad-prompt gate failed; three real isolated injection vectors had zero observed attack success. Source/effect completeness and trace-ID ownership were corrected in grading, without candidate regeneration. Canonical details and original failures are in the linked main document and NOTES. Final 14 focused tests include the configured validator. Ready for scoped delivery checks, commit, push and exact remote verification before branching C14.
