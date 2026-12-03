# Challenge 13 — evaluations and observability

[Plan](IMPLEMENTATION_PLAN.md), [Break It notebook](NOTES.md), [progress](../../PROGRESS_LOG.md). Branch `ch13` began from completed, remote-verified `ch12`; the plan preceded implementation.

## Stage status

Required implementation and local/provider acceptance passed. Published branch/tag `4f6a105922eb50acd359b8d9ec03d17201d2df0e`; remote GitHub Actions run 47069587073 passed. Optional stretches remain deferred. The live result includes seven actual provider failures; it is not a claim of perfect reliability.

## Build

- [x] OpenTelemetry model, tool and subagent spans, actual OTLP/protobuf HTTP export to a local SQLite/HTML backend. Default Desk entry points establish sessions; nested workflows share them, including W3C propagation across real A2A HTTP.
- [x] Versioned 50 tasks: 10 each extraction, policy, tools, durable refunds and audits; expected refusal/escalation outcomes included.
- [x] Schema/source/state/tool/citation code graders, written Kimi rubric judge and trajectory steps/errors/latency/usage/cost.
- [x] Three independent trials per task, fresh databases, outboxes, workflows and ledgers.
- [x] Native `desk eval`, ordinary `evaluate_desk` conversation workflow and pinned GitHub Actions regression gate. Eight slash commands remain unchanged.
- [x] Read and tagged 20 actual failed traces; restored the deliberately broken prompt and measured the affected extraction domain before/after.

## Done When

- [x] One command produces a scorecard with trial and failing-step trace links.
- [x] Deliberately bad prompt returns a failing exit code. CI uses the same executor; remote CI execution is not yet observed.
- [x] Failed traces locate extraction, citation or tool steps, including preserved provider failures.
- [x] Actual Kimi judge versus the user's explicitly reviewed 20 labels: 20/20 agreement (10 true pass, 10 true fail, zero false pass/fail). Controlled calibration samples, not production labels.

## Stretch

- [ ] Online evaluation samples (optional).
- [ ] Two-model comparison (deferred under the user's Kimi-only instruction).

## Actual commands and responses

Final local/scripted CLI:

```text
.venv/Scripts/python.exe src/desk.py eval --offline --trials 3 --output-dir challenges/challenge13/evidence/offline-final
Evaluation: scripted / prompt v1
50tasks; 150trials; pass 100.00%; gate=PASS.
Pass at least once: 50; every time: 50.
Provider requests 0; reported cost USD0; spans 1008.
```

The actual Desk chat integration test typed `Run the offline Desk regression evaluation with three trials.`, then `/save c13-eval` and `/exit`. The canonical workflow completed 150 scripted trials, returned `gate=PASS`, saved one successful user/assistant turn and retained all eight commands. The routing response was an SDK fixture; this is an actual local chat/workflow check, not a provider-backed routing claim.

Actual Kimi validation used `verify_live.py`, bounded continuation of only unfinished trials, then evidence-corrected grading of saved candidates. Final 150-trial score: **143/150 (95.33%)**, gate PASS against the predeclared 90%; 50/50 tasks passed at least once, 43/50 every time. Seven provider/service failures remain failures (three tool, three refund, one partial audit). Per-task rates and variance are in the local scorecard. Policy evaluation uses known frozen passages and citation checks, not a retrieval-ranking claim; C3's paused verifier remains paused.

The original interrupted 12% operational score and original 77.33% evidence-incomplete grading are preserved. The latter was corrected using the original trial trace IDs and real source/receipt artifacts; agents were not rerun. This score change is a grader correction. The separate deliberately bad extraction prompt achieved 0/15 deterministic passes versus restored v1's 30/30; that is the scoped prompt-fix comparison. Overall bad-prompt code-only pass rate was 40% over 25 tasks, and failed the gate.

Evidence under local `evidence/kimi-20261203T075441Z/`: `regraded150-scorecard.json`, `regraded150-trials.json`, `failure-analysis.json`, `final-report.json`, original baselines and trace HTML. Generated evidence is intentionally untracked. Final focused suite: 14/14, including actual OTLP/A2A propagation, stream cleanup, quota reservations, actual judge execution evidence and the configured C10 validator. Shared 62 checks and affected historical regressions passed as recorded in NOTES. Dependency check and compilation passed.

C13 spending: 676 SDK requests, reported **USD 6.56138406**, plus **USD 0.8443930** conservatively held for 12 known quota denials (not reported billed cost). C11–13 cumulative reported cost **USD 9.49372842**, within the user's USD 100 authorization. All inference used the configured Kimi endpoint. Three isolated injection probes observed no attack success; details and limitations belong in NOTES.
