# Challenge 7 implementation plan — The agent loop, from scratch

**29 November 2026 (Asia/Calcutta): core implementation, offline/local checks and bounded real-provider verification complete for the explicitly configured paths below.** This is the ordered implementation/status checklist. Actual commands, responses, draft body, stage evidence and limitations live in [challenge7.md](challenge7.md). Real C7 verification used22/24 authorized counted SDK calls; sending never occurred. A small authorized Break It experiment is recorded only in NOTES.md. Reviewed local commit is authorized; no push.

## 1. Authority and approved scope

Authoritative requirements are the user's supplied Challenge 7 text and [source-extracted.txt](../../documents/references/source-extracted.txt), physical [PDF page 10](../../documents/references/agentic-ai-15-challenges.pdf): **The agent loop, from scratch**, Intermediate, source estimate one day. Use raw SDK, no agent framework; MCP belongs to Challenge 8.

The user first authorized a plan, then isolated missing test-data preparation, then approved implementation and offline/local tests. **D-B approved:** opt in once at agent-session start, no per-message switch, ordinary Desk conversations keep C6 defaults. **D-C approved runtime defaults:** 8 model steps, 120 seconds, 64,000 reported-token checkpoint. These runtime limits are not an API spending allowance. Later, the user approved real verification and delegated the request limit; the coordinator selected24 total calls/1024 output each/no retries. This is a separate C7 ledger, not a literal user-selected24 or reuse of exhausted older budgets. The user delegated draft cardinality to implementation judgment unless the source specified it; the source does not, so **one consolidated customer apology** is an implementation choice, not a PDF mandate or an explicit human cardinality selection.

Branch `ch07` remains based on `82213806ca96270a1241ecc05047eac0af81972c` (completed C6). No history/stash/branch changes during implementation. Both configured accounts, natural-chat original/Sonnet and explicit-workflow Sugan/Kimi routing, eight slash commands/dark palette, C3 schema bridge/verifier pause, C4/5 baselines and exhausted previous ledgers remain preserved. No dependency, server, provider fallback or hidden classifier was introduced.

## 2. Source-to-implementation mapping

| Source item | Owner / acceptance evidence | Current status |
| --- | --- | --- |
| B1: model(history + tools), execute calls, append results and repeat; otherwise finish | [engine.py](../../src/agent_loop/engine.py), exact native transport replay and [dependent local demo](challenge7.md#actual-local-conversation-demo--mocked-model-real-local-work) | Implemented; offline/local pass; real Sonnet autonomous selection passed with explicit compact thinking |
| B2: max steps, token/cost budget, wall time and identical-call detector | [limits.py](../../src/agent_loop/limits.py), engine boundaries/reservations/partial report, focused tests | Implemented checkpoints/stops; explicit precision/cancellation limits below |
| B3: `draft_email(to, subject, body)` writes outbox only, sends nothing | [drafting.py](../../src/agent_loop/drafting.py), real UTF-8 envelopes/receipts, dedup/collision/failure checks | Implemented and locally verified; no sending capability |
| B4: model selects when/what to search/re-search | Native `search_policies` wrapping C5, no eager retrieval/hidden rewrite; changed-query tests + cached CPU retrieval | Real initial search observed; changed-query re-search offline verified; no extra live re-search claim |
| B5: readable tool/arguments/result-size/token trace per step | Engine events + feature registry bounded durable JSONL | Local trace passed; raw usage kept separate from estimates |
| D1: C6 Apex task completes end-to-end in one run | Labelled existing-customer **Alder Packaging equivalent**, exact fixture expectations and real tools/outbox | Real configured Sonnet equivalent passed5steps; independent source/draft/session audit passed; no literal Apex run claimed |
| D2: deliberately impossible task stops on budget and reports managed work | [Actual local budget-stop record](challenge7.md#actual-impossible-task-budget-stop--mocked-decisions-real-local-calculator) | Real Sonnet3-step cap passed:2 completed calculations,1 pending,no extra call |
| D3: trace readable enough to follow run | Five-step source/result/draft/final trace and partial-stop trace in main record | Local pass |
| Optional Stretch: todo-list tool; compare step counts with/without | Same task/model/settings and actual measured counts if later selected | Implemented optional in-memory tool; matched real pair measured5steps without versus6with; no general improvement claim |
| Break It: IDE teammate reuse; add one external capability/count glue; 5 agents ×10 systems | Future actual IDE/third-party experiments, reproducible glue-line count, integration-scaling assessment | Actual authorized custom experiment recorded in NOTES.md; no actual IDE assistant tested or MCP/write integration added |

A loop skeleton or unchanged-data refusal is not acceptance. The full user-approved Alder equivalent now has real configured-model evidence, separately from retained mock/local tests. Provider-default thinking failed the small output cap; passing Sonnet runs used the supported explicit `--agent-thinking compact` path. Minor final body-bound/receipt-display revisions are offline verified, not a fresh Sonnet rerun; main record preserves that limit.

## 3. Data decision and completed preparation

- [x] Directly inspect `data/`: **500 orders, 1,500 items, 80 customers, 200 products, 30 emails, 10 policies**, plus pricing-mismatch data. No Apex orders. Orders have recorded order/ship/delivery dates but no promised/expected-delivery or recipient/customer-ID column. Catalog stock is a snapshot, not history; no promised-delivery phrase was found in the email inspection. Customer statements/requested dates/carrier estimates are not agreed delivery promises.
- [x] Reuse **Alder Packaging LLC's 7 orders /21 items** and explicit synthetic sender in [EM-002.txt](../../data/emails/EM-002.txt). The customer name is incidental to the learning goal; this is honestly labelled an equivalent, not Apex data.
- [x] Under the user's conditional data-creation authorization, retain [prepare_fixture.py](prepare_fixture.py). It creates [isolated fixture](../../data/challenge7/customer-workflow.fixture.json) and [validation](../../data/challenge7/validation.json), both ignored under existing `data/`. Differing existing outputs are refused, not overwritten.
- [x] Preserve all canonical rows/IDs/monetary values and source quote spans; add only labelled synthetic promises, fixed **2026-08-01T12:00:00Z** UTC clock, boundary overlays and controlled zero/partial-stock overrides. Copied stock is a controlled test snapshot, not stock at that historical clock or evidence of restocking.
- [x] Validate 9 cases: populated eligibility, exactly five days, plus/minus one second, on-time, unknown promise, cancelled overdue, no matches and missing recipient. Three in-memory negative checks reject changed source row, expected ID and policy quote. Deterministic rerun matches; 43 canonical file hashes unchanged. These are assistant-prepared expectations, not human-reviewed labels/model results.
- [x] Base qualifying IDs are **MS-10099, MS-10179**; seven SKU snapshots cover zero/partial/sufficient stock and source selling units. A customer-level expected draft count of one is now also the chosen runtime prompt policy, overridable by an explicit user request.

`list_orders` is now feature-scoped, read-only and paginated; the original five C6 tools remain available. In canonical mode, unknown promises/recipient stay unknown and cannot produce fabricated lateness. No DB migration, canonical fixture overwrite, invented customer, history or production recipient approval occurred. The earlier fixture-versus-existing permission question is superseded and must not be reopened.

## 4. Concrete ownership and integration

| Owner | Implemented responsibility |
| --- | --- |
| [engine.py](../../src/agent_loop/engine.py) | Native model/tool state machine, original question/successful history, stop/partial/final validation and trace |
| [limits.py](../../src/agent_loop/limits.py) | Validated explicit defaults, reported usage/cache accounting and optional priced checkpoint |
| [tools.py](../../src/agent_loop/tools.py) | Strict feature schemas, registry extension, pinned sources, isolated fixture/canonical enumeration and local draft adapter |
| [drafting.py](../../src/agent_loop/drafting.py) | UTF-8 outbox-only content-addressed publication, validation/dedup/receipts |
| [model.py](../../src/model.py) | Existing shared single-request native streaming plus optional deadline/invocation hooks and finite timeout option; exact native reasoning/signature replay remains in ephemeral memory |
| [registry.py](../../src/tool_calling/registry.py) | Small reusable definition-table extension; C6 five-tool default and API preserved |
| [desk.py](../../src/desk.py) | Session-start `chat --agent` and explicit `ask --agent`; ordinary C6/skill/slash dispatch remains; accepted text only in sessions |
| Existing root configuration/session/presentation/telemetry | Shared account/model selection, save/load/reset, real deltas/progress/usage; no duplicate feature app shell |
| [test_agent_loop.py](test_agent_loop.py), [verify_local.py](verify_local.py), [demo_local.py](demo_local.py) | Guarded offline tests, affected C6 regression and actual local demo captures |

The CLI spelling is a routine implementation choice under implementation authorization, not a separate historical user vote. Agent mode advertises seven business tools; extraction/ingest remain direct commands and are not autonomously repeated agent tools. No ninth slash command. Agent chat keeps natural chat purpose; explicit agent ask keeps task purpose. Same client/model throughout a run. Engine owns the first selection: no double selection/classification.

## 5. Ordered todo — contracts and safeguards

- [x] Preserve C6 coordinator's one-independent-batch behavior; separate C7 coordinator/registry adds only required enumeration and outbox writing.
- [x] Strict input schemas/extra-field rejection; bounded deterministic customer pages, exact IDs/decimals/units/source labels, unknown promises and explicit continuation. No arbitrary SQL/shell/model paths, source mutation or email sending.
- [x] Session opt-in/defaults wired once; local slash workflows remain usable without an answer-client call. One-shot explicit agent ask is also implemented; per-message opt-in is unnecessary inside an enabled session.
- [x] Model attempts reserve before transport; actual SDK invocations are separately counted. Initial selection and final synthesis count, failures are consumed, hidden SDK retries are rejected, no fallback or free summary request.
- [x] Step0/1/last-step semantics: 0 means no inference/tool work; 1 may accept direct final but cannot execute a batch needing another response. Reject invalid/bool/negative/nonfinite limits. Valid final at exact last permitted boundary may complete; exceeded checkpoints/deadline or invalid final cannot.
- [x] Reported usage includes separate input/output/cache fields once; raw total/reasoning preserved, not double-counted. Known usage on rejected protocol output survives; unknown usage remains incomplete and conservatively reserved rather than silently refunded.
- [x] Approved token behavior is **reported checkpoint**, not hard total-token counting. Reserve output before request; a final input can overshoot the checkpoint and is stopped afterward. Strict total-input mode is not offered/implemented. Do not claim a char estimate is a verified tokenizer.
- [x] Optional cost checkpoint requires positive finite budget plus explicit model-bound input/output/cache prices; missing rates fail preflight. Output-price reservation and observed-cost boundaries are enforced; input-price uncertainty means this is not a monetary hard ceiling. No current cost estimate or live spending authorization is implied.
- [x] Monotonic run deadline checked before/after requests/tools, during native stream events and before draft publication. Finite connect/read waits, close-stream cleanup, no later operations after expiry. Non-cancellable blocking I/O may return late; no immediate/remote-cancellation or hard-real-time guarantee.
- [x] Repeat identity uses validated/default-expanded arguments and stable JSON/tool name. First identical repeat reuses pinned result/error without executing again; next duplicate stops. Same-batch duplicates correlate to separate native IDs. Changed queries remain distinct even if evidence repeats; no semantic paraphrase classifier. Other budgets bound novel unproductive searches.
- [x] Typed partial result lists completed/failed/pending work, usage/unknowns, draft receipts/uncertain effects, attempts and trace. Local rendering makes no extra model call and cannot become a successful session turn.
- [x] Durable bounded trace logs every emitted call, including protocol-invalid/stopped calls, actual execution/reuse/errors and result byte sizes. Draft/large arguments use hashes/sizes; no full bodies/private reasoning/secrets in audit dumps. Trace failure prevents acceptance/more work.

## 6. Ordered todo — native loop, retrieval and writing

- [x] Accept only prior completed successful text exchanges; retain original question. Within a run, replay complete native assistant reasoning/signature/tool blocks and correlated result batches without trimming native pairs.
- [x] Empty/no-tool final, malformed streamed JSON, missing/duplicate/reused IDs, stop/call mismatch, truncation and invalid usage fail honestly. Mixed valid calls can have individual structured errors/successes. Batch identity rejects before effects; later dependent calls consume actual earlier results. Partial batch interruption retains completed/pending effects but never sends half-paired continuation history.
- [x] No automatic failed-tool rerun. Model may select a different valid action within remaining limits; identical retries are cached/repeat-bounded. A stopped last-step batch does not execute just to fabricate progress.
- [x] Agent-selected local policy retrieval/re-search, no eager retrieval/hidden rewrite. Preserve exact returned text/IDs/date selection from C5, full evidence contracts and accumulated citation provenance. Pin source/index manifest; stop source/ID-body conflicts. No results and missing/stale/incompatible index errors are explicit; reject oversized result/native context instead of clipping. Results are data, not executable instructions. C5 baselines/context design are unchanged.
- [x] Validate final policy citation IDs against actually returned passages; require citations when policy evidence was used. Draft bodies also validate citation format. Reuse existing narrow product-equation guard, not a new semantic verifier. Citation-format acceptance does not establish semantic truth.
- [x] `draft_email` validates explicit recipient/subject/body (254/200/10,000-character limits), preserves UTF-8 and ordinary body newlines, rejects header/unsafe control injection. Missing recipient produces a structured error/clarification, not fabricated address or D1 success.
- [x] Internal SHA-256 filenames under local outbox; reject path/link/reparse ancestors and overwrites. Exclusive same-directory temporary write + flush/fsync then Windows non-overwriting rename; actual Windows collision check passed. POSIX hard-link publication remains untested on this platform. Initial Windows hard-link access failure was corrected, not hidden. No `os.replace`/destructive fallback or absolute power-loss durability claim.
- [x] Content hash is operation identity: same recipient/subject/body recovers one receipt even under new native IDs/runs; changed payload has a new identity, while conflicting existing same-hash content fails. Incomplete temporary files are not completed drafts. Receipts survive later synthesis/log/interruption failure; uncertain publication/readback stops for explicit inspection rather than silently rerunning. No send/network-email action exists.
- [x] Only real provider deltas/real local progress; rejected/interrupted drafts visibly marked. Save/load/reset use accepted text, never restart native partials or side effects. Stop reports retain real draft receipts independently of conversational success.

## 7. Ordered todo — completed offline/local verification

**Latest evidence:** [canonical verification record](challenge7.md#verification-and-remaining-gates), [final verification summary](evidence/tests-20261129T162652619815Z/summary.json), [saved dependent/stop report](evidence/local-20261129T162201572335Z/report.json). **50 C7 focused +56 affected C6 regression tests passed** (106 total), with both `boto3.client` and `boto3.session.Session.client` blocked. Tests are not live provider acceptance.

- [x] Native casual final, exact replay/signatures/original question, multi-step dependencies, mixed errors/batches, invalid/missing/reused identity, malformed/truncated/empty output and available/unknown usage.
- [x] Steps0/1/exact-last boundaries; output reservation/token/cost stops; missing prices; failed attempt accounting; SDK retry rejection; deadline before request and after a tool prevents later work.
- [x] Repeated default-normalized args, same-batch dedup, changed-query re-search, ID/body conflicts and pinned-source failure. Missing source/index behavior remains inherited from C5/structured backend errors; no new downloads/reindexing.
- [x] Real outbox body/receipt/dedup/no-overwrite/Windows collision; malformed recipient/header/control fields; publication failure; receipt after synthesis/log failure and explicit uncertain-write stop. Recovery uses real existing envelope, not a simulated sent email.
- [x] Real dispatcher tests for natural agent session and explicit task agent ask, same-client/model routing, no double selection, accepted versus failed persistence, save/load/reset and explicit skill boundary; eight menu entries/C6 defaults preserved.
- [x] Full labelled Alder dependent local demo: **five mocked-native requests, 12 successful real local operations**, exact two qualifying orders, seven stock checks, actual cached CPU BGE/MiniLM policy retrieval, one real outbox draft and accepted session pair. Model decisions/text are mocked; mock token metadata is not actual provider usage/cost. Forty-three canonical hashes unchanged.
- [x] Impossible controlled sequence: three mocked requests, two real calculations, max-step stop with third call pending/no extra synthesis/no successful saved turn. Readable trace ties every step to arguments/result sizes/usage/receipts.
- [x] Real Sonnet dependent success and impossible budget stop; explicit Kimi calculator/native replay smoke; actual saved quotes/IDs/stock/draft/session source-audited. Source passages are unchanged, full diagnostics local. Live initial retrieval observed; re-search capability has offline coverage only. Prior ledgers remain unchanged.

No unrelated C3 terminal repair/live email batch or full baseline rerun was added. The reusable C7 runner records timeouts/failures as failures/incomplete rather than overall pass. Local report includes implementation hashes and actual source/tool/draft captures.

## 8. Completed bounded verification, optional comparison and delivery

- [x] Bind a new C7 ledger to approved existing account/model/endpoint, synthetic Alder/arithmetic questions and source fingerprints, cap24/output1024/no retries. Reserve before every actual SDK invocation, retain failures, no reset/probe/fallback. **22 calls used,2 unused**; source/old-ledger/credential hashes matched. [Canonical actual live demos](challenge7.md#real-provider-verification--completed-bounded-run).
- [x] Preserve failed initial restricted-network attempt, provider-default truncation and Kimi schema error. Fix only concrete issues: supported explicit compact-thinking invocation, full diagnostics stored locally with exact passages unchanged, provider-compatible10000-character draft schema and verified local receipt display. No model/account switch, hidden harness-only setting or output-cap increase. No full provider-default complex-task pass claimed.
- [x] Real configured natural conversation:5steps,12 real operations, all two qualifying orders/seven items/stock/policy/draft/session checks pass. Impossible task:3steps,2 completed calculations,1 pending/no accepted turn. Kimi:2-step calculator replay yields561000.00. Main record owns actual inputs/responses, not this checklist.
- [x] Optional `--agent-todo`:1–12 in-memory plan strings, no authority/writes/budget bypass. Same question/model/settings/corpus comparison: baseline5steps versus todo6, both source/draft checks pass. One pair is not evidence of general improvement.
- [x] Authorized Break It experiment completed; actual protocol/HTTP/glue/scaling record is [NOTES.md](NOTES.md). Do not duplicate its prompts/results here or claim real IDE assistant acceptance. No C8 MCP or third-party write/message.
- [x] Final focused/regression verification:50C7+56C6 tests; zero surprise model calls. Saved-source audit checks43 canonical files plus.env/three old ledgers; known usage and missing metadata remain distinct. No production correctness/strict monetary guarantee.
- [x] Final staged-diff/ignore/secret/doc review passed for the24-file task scope; deliver the authorized **new local commit**. No amend/history rewrite/branch switch or push. Exact Git result is reported separately after execution.

Optional experiment ownership: `src/agent_loop/github_experiment.py` supplies only explicit public GET capability; `todo_experiment.py` supplies only in-memory planning. `validation_budget.py`, `verify_live.py`, `review_live.py` are reproducible counted-validation/source-audit helpers. Their generated artifacts remain ignored, not committed. Exact transport/account/model settings and the default-versus-compact distinction are in the main record.

## 9. Documentation, Git visibility and completion boundary

[challenge7.md](challenge7.md) owns requirements/decisions/stages/general demos/tests/results. This plan links canonical evidence instead of duplicating transcripts. `NOTES.md` is reserved only for actual Break It. Preserve C4 root notes and C5/C6 records; no competing notebook/root plan.

Existing `data/` and `.desk/` ignores preserve test data/models/logs. Narrow new `/challenges/challenge7/evidence/` and `/outbox/` ignores keep generated captures/ledgers/drafts local; source/tests/docs remain visible. Ignoring is not deletion. No credentials, canonical data, downloaded caches or raw provider evidence should be staged. A scoped local commit was requested after successful final review; generated artifacts/unrelated files must stay excluded. Push was not requested.

**Current status:** core source requirements and configured real-provider acceptance checks are complete for the labelled equivalent task; optional comparison and actual bounded Break It record are saved. Explicit compact thinking was required for the measured Sonnet full task; provider-default full-task acceptance is not claimed. All source/draft/data/ledger limits remain visible. Final review passed; this is the authorized local-commit scope, with the resulting Git identity reported separately. No more live requests/new approval are needed for this measured scope. No push.


## Ordinary conversation follow-up - 3 December 2026

The separately authorized follow-up adds a conversation registry around the
selected engine capabilities, preserving standalone commands and workflow source/
validation/batch contracts. Natural selection chooses the workflow or dependent
business loop without an extra selector request. New drafts default to
save/outbox. Readable trace and nested accounting remain separate from canonical
assistant text. Actual changed-code checks, limitations, retained failures and
live proposal belong in [challenge7.md](challenge7.md), not duplicated here.
After focused validation, publish ch07 and integrate/check/publish ch08, ch09 and
ch10 in order, retaining dynamic MCP/context/policy/journal boundaries. No new
provider execution or reuse of old live allowances is authorized by this plan.
