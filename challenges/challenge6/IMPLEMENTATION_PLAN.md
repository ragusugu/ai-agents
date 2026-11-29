# Challenge 6 implementation plan — Tool calling

**Resumed 29 November 2026 · offline/local implementation authorized.** The user explicitly resumed and requested the full Challenge 6 implementation. The user subsequently authorized the bounded 16-request live verification and later one targeted mixed conversation (conservatively bounded at two SDK calls); both scopes are exhausted and separately recorded. The user subsequently authorized a scoped local commit after final review/checks; push remains unauthorized. [challenge6.md](challenge6.md) owns requirements, implementation choices, actual demos/results and limitations.

## Ordered todo — execute one by one

- [x] Recheck branch `ch06`, worktree, source requirements and saved decisions; preserve existing work.
- [x] Implement strict contracts and all five real local backends, safe Decimal calculator, structured errors and every-call logs.
- [x] Add policy-only eligibility before C5 candidate selection; preserve default C5 behavior and indexes.
- [x] Implement replayable native streaming transport and a single tool-call round with correlated results and final synthesis.
- [x] Retain explicit `ask --tools` compatibility; later user instruction also enables native business tools in plain conversation without a switch. Preserve eight commands and configured account/model selection.
- [x] Run guarded offline correctness/integration/regression tests; diagnose and fix failures.
- [x] Capture actual local-tool and mocked-provider CLI/chat demos; read-only cached policy retrieval when feasible.
- [x] Document implementation choices, evidence and exact live-verification limits; retain optional Stretch as unrun and link the subsequently executed real Break It record.

Implementation choices: `src/tool_calling/`, native plain-chat selection plus compatible explicit `--tools`, bounded Decimal `+ - * /` with parentheses/unary signs, category/min-price/max-price/in-stock filters and stable capped catalog results. These are current implementation choices, not retroactive claims of earlier specific user approval. No Apex fixture/data mutation or list-orders/write tool will be added. Existing canonical data and prior evidence remain unchanged.

## Natural conversation follow-up — latest user direction

- [x] Supersede opt-in-only plain chat: advertise the five business tools alongside existing skill capabilities and let the conversation model choose relevant tools or none.
- [x] Reuse the native first selection response; execute validated read-only calls, return correlated results and synthesize once, without a classifier call or keyword routing.
- [x] Keep the existing conversation model/account for both natural-chat stages, explicit task-mode Kimi routing, skill dispatcher and eight commands. No settings or credentials change.
- [x] Verify 42 C6 tests plus 13 skill and 38 RAG/integration tests, and eight real-local/mocked-model plain-chat demos. [Canonical evidence](challenge6.md#natural-conversation-follow-up--actual-offline-verification).
- [x] Complete later explicitly approved bounded live verification; retain the final arithmetic-guard live retest and optional Stretch as unrun. No commit/push.

## Bounded live verification — completed within approval

- [x] Enforce one fresh, durable 16-attempt ledger across original/Sonnet and Sugan/Kimi, max 1,024 output tokens, no automatic retries/probes/fallback.
- [x] Run actual natural known-order, calculator, missing-order, two-tool, catalog/policy, casual, explicit Kimi and Break It cases. Preserve failed attempt and actual answers.
- [x] Diagnose/fix native SDK tuple serialization; offline schema regression and targeted live catalog/policy retest passed.
- [x] Record the mixed answer's false discounted-total equations; add a prompt clarification and narrow arithmetic rejection guard. Latest offline C6 suite: 50 passed.
- [x] Save actual general demos in [challenge6.md](challenge6.md#bounded-real-provider-verification--actual-demos), and only the actual Break It experiment in [NOTES.md](NOTES.md).
- [x] Later human-requested single mixed-conversation retest passed under committed final guard, using a separate conservative 2-call bound; original 16/16 ledger unchanged. This tests the selected prompt, not adversarial/general guard coverage.
- [ ] Optional degraded-description Stretch: not run.

Core required mechanisms are demonstrated; the main document preserves the observed semantic caveat and exact post-fix evidence boundary. Raw evidence/ledger remain local and ignored.

## Final review and delivery

- [x] Review accumulated feature/transport/integration changes and exact Git candidates; preserve unrelated work and ignored evidence.
- [x] Correct arithmetic-guard false positives while preserving rejection of the actual bad stored-total equations.
- [x] Run 55 C6 +38 relevant RAG +13 skill checks and a fresh eight-case local/mocked-model E2E run; no new provider calls.
- [x] Record final review, tests and exact unchanged live-evidence limitations in [challenge6.md](challenge6.md#final-review-before-local-commit--29-november-2026).

Local commit is authorized after staged secret/scope/whitespace verification; actual commit identity and remaining status are reported in chat. No push or branch switch.

## Supplemental single-turn verification — completed follow-up

- [x] Recheck clean `311dfb2` / `ch06`; preserve committed production code and original ledger.
- [x] Verify lower-bound ledger behavior with five focused offline budget checks.
- [x] Execute exactly the original mixed MS-10422/MS-VLV-0200 natural question with actual native selection and final answer: two calls, max 1,024 output tokens each, no retries/probes.
- [x] Check first-response batch/IDs, SQL/CSV facts, absence of false equations, complete logs and successful text-only persistence; selected prompt passed under the final guard.
- [x] Save exact demo and the changed evidence boundary in [challenge6.md](challenge6.md#supplemental-targeted-mixed-conversation-retest--29-november-2026). Preserve original failed answer and Break It-only notebook unchanged.

This verification/documentation follow-up is separate from the prior commit. The user subsequently authorized a new local commit after review; its identity is reported in chat. No amend or push is authorized/performed. Optional description ablation and broader live guard coverage remain unrun; no further paid call is allowed by this single-turn request.

## Source requirement map

Follow **Challenge 6: Tool calling**, [source-extracted.txt](../../documents/references/source-extracted.txt), PDF page 9, and the matching text supplied by the user. The source requirements are the implementation target. The user approved opt-in activation and subsequently authorized full offline/local implementation with routine choices. Files, syntax, filters and grammar below are implementation choices, not additional PDF requirements.

| Source requirement | Planned coverage |
| --- | --- |
| B1: five tools with JSON-schema parameters | Section 2 defines `get_order`, `search_catalog`, `check_stock`, safe `calculate` and the C5-backed `search_policies`; expose all five together in tool mode so the model selects relevant call(s) |
| B2: complete request/tool/result/answer round trip | Section 3 returns validated, real execution results to the model for its final answer |
| B3: structured tool failures, not crashes | Sections 2–4 cover correlated error results and failure-path verification |
| B4: two requested tools at once | Sections 3–5 cover two independent calls in the same model response, with separate results |
| B5: careful descriptions and every-call logging | Sections 2, 4 and 6 cover useful descriptions, every requested call and optional description comparison |
| D1/D2/D3: database status, calculator maths, graceful unknown order | Section 5 defines source-grounded acceptance demonstrations for all three |
| Stretch: deliberately worsen one description | Section 6 compares actual tool selection; optional and not assumed to degrade |
| Break It: the exact Apex delayed-orders/stock/apology/policy task | Section 6 records the observed one-round limitation; no repeated agent loop or hard-coded dependent sequence |

Todo checkmarks above track completed offline/local work; actual results and source limits are in [challenge6.md](challenge6.md#verification--actual-offlinelocal-evidence). The subsequent 16-request authorized live outcomes and exact limitations are linked from the main record.

## 1. Confirm the boundary and decisions

Use the raw Bedrock SDK; no framework for Challenges 1–7. Preserve plain-chat Sonnet/original and workflow Kimi/Sugan routing, all eight slash commands, existing extraction/ingest workflows, separate advanced/naive indexes and all credential assignments. Challenge 5 human review, LLM reranking fallback and context-window redesign stay deferred.

**Latest approved decision — 29 November 2026:** plain Desk conversation must call relevant tools naturally without flags. This supersedes the earlier opt-in-only conversation decision. The model sees capability but executes only selected calls; casual replies run no business tool. Ordinary CLI ask stays unchanged, explicit `--tools` remains supported and no slash command is added.

The [main decision record](challenge6.md#decisions--approved-and-implementation-choices) records the new implementation scope and selected routine choices. Preserve provider, currency and source data. Native tools are available to the existing Sonnet conversation model by the latest explicit user request; both stages of that native conversation stay on the same chat model. Explicit workflow/task calls continue to use Kimi.

**Scope:** one model request, zero or more independent tool calls in one batch, then at most one model synthesis request after results. A second tool request is a visible one-round limitation, not a new execution loop. Two tools in one batch are required; thread-based simultaneous execution is not required by the PDF. No write/cancellation/refund/email/outbox tool is part of Challenge 6.

## 2. Define strict tool contracts and local results — B1/B3/B5

Implementation locations:

| Proposed location | Responsibility |
| --- | --- |
| `src/tool_calling/contracts.py` | Five input/result contracts, JSON schemas and carefully scoped descriptions |
| `src/tool_calling/backends.py` | Read-only SQLite/catalog adapters and bounded decimal evaluator |
| `src/tool_calling/registry.py` | Allowlisted name lookup, argument validation, uniform results and every-call events |
| `src/tool_calling/round_trip.py` | A single tool-call batch and one final synthesis, with stable call/result identity |
| Existing `src/model.py` | Shared native provider transport, complete tool-use/result blocks and streaming |
| Existing `src/desk.py`, `session.py`, `presentation.py`, `telemetry.py` | Approved entry wiring, successful sessions, real progress, usage/accounting |
| Optional reusable `skills/tool-calling/SKILL.md` | Only if a reusable skill is requested/approved; never an automatic menu addition |
| `challenges/challenge6/test_*.py` | Meaningful contract, local backend, round-trip and integration regressions |

Keep provider/configuration/CLI/chat/session/presentation/telemetry shared at `src/` root. They remain outside the feature package. Reuse pinned SQLite/CSV/Decimal/Pydantic/SDK support where compatible; no extra dependency is selected by this plan.

Tool-specific implementation and checks:

| Tool | Source and implemented behavior | Required checks |
| --- | --- | --- |
| `get_order(order_id)` | Parameterized exact-ID lookup in read-only `data/orders.db`, join real `order_items`; report only stored customer/status/dates/carrier/totals and line items, with source identity. Never infer tracking, promised delivery or a real-time carrier event. | Existing order and all its lines match SQL; unknown valid ID → structured not-found; malformed input/locked/missing DB → typed error; no source mutation |
| `search_catalog(query, filters)` | Search the complete current 200-row CSV, preserving identifiers and original decimal strings; apply only agreed filters and deterministic ranking/order. Distinguish total matches, returned rows and any agreed limit. No Chroma stock snapshot as authoritative current lookup. | Exact SKU and text queries, each filter/boundary, no matches, invalid filter, bad/duplicate source rows; no silent partial-catalog loading |
| `check_stock(sku)` | Exact SKU lookup in the same current CSV; return numeric quantity with selling-unit/spec context and snapshot provenance. No reservation or historical restock claim. | Known positive/zero stock and unknown SKU; source changes reflected on subsequent lookup; quantity/unit fidelity |
| `calculate(expression)` | Implement a bounded decimal parser without `eval`, `exec`, imports or arbitrary function/attribute access; return canonical numeric result and clear errors. Preserve digits/decimal precision; handle policy rounding explicitly rather than float arithmetic. | `340 * 1875 * (1 - 12 / 100)` → `561000`; zero division, invalid grammar, nonfinite numbers, excessive length/depth/magnitude and code-injection strings reject deterministically |
| `search_policies(query)` | Wrap [retrieve_advanced](../../src/advanced_rag/retrieval.py), returning real chunk IDs/text/source/date/provenance and trace rather than calling `cmd_ask` to generate an answer. Retain local BM25+dense/RRF/cross-encoder and applicability behavior. | Known/current/historical/comparison queries, no evidence, missing index and explicit oversize errors; returned citations belong to actual supplied chunks |

**Policy-only scope deserves an explicit implementation check:** the advanced index contains both policies and catalog rows, and `retrieve_advanced` currently lacks a policy-only selector. Dropping catalog candidates after keep-five can hide relevant policy evidence. Prefer a backwards-compatible eligibility constraint applied before dense/BM25/reranking, preserving the default C5 path and fixed corpus; confirm the narrow change during implementation review. Do not reindex or sample a new corpus merely to wrap retrieval.

A tool query should describe its standalone policy intent, dates and identifiers. Proposed local adapter calls retrieval without history rewriting (`history=None`, `rewrite=False`) so a tool execution does not make a hidden extra LLM call. The tool-selection model sees permitted successful history. If a different history contract is desired, decide and count its calls explicitly before implementation.

Use an allowlisted registry, strict schemas and clear tool descriptions covering when to call, required facts, source limitations, outputs and failure meanings. Never send model-produced SQL or shell text for execution. Invalid arguments, unknown tools, not-found records, evaluator failures and storage/retrieval exceptions become structured results such as `ok=false`, a stable error code, safe message and retryability; they are returned for the matching tool-use ID. Do not expose secrets or raw credential/provider internals. Process interruption must remain an interruption, not a fabricated tool error/success.

Log every requested call: turn/call ID, tool, validated arguments or rejection, source fingerprint, start/duration, result status and safe result/reference. Include unknown/invalid/failed calls and both members of a batch. Logs and sessions must distinguish real local execution, mocked model events and real provider events. Runtime call logs are local-only under `.desk/tool-calls/`; canonical captured checks are linked from the main record. Secrets are never arguments or logs.

## 3. Implement the native round trip — B2/B3/B4/B5

Existing SDK service definitions expose `toolConfig`, `toolUseId/name/input` and `toolResult` with `success/error` status. The installed contract was checked and the subsequent bounded run demonstrated native Sonnet and Kimi tool/result round trips. That finite evidence does not certify every model or future configuration.

1. Pass original user request and permitted prior successful history plus **all five tool schemas together** to the task-model client in tool mode. Let the model select the relevant call(s); do not replace tool selection with a hard-coded question-to-tool sequence. Resolve account and model together through [configuration.py](../../src/configuration.py) and [model.py](../../src/model.py).
2. Collect complete native assistant tool blocks with exact IDs, names and JSON arguments, preserving necessary assistant content for valid provider message replay. Existing `call_model` flattens text, and the streaming helper returns parsed tools without a complete replay message; extend shared transport narrowly rather than inventing text that looks like a native tool call.
3. Validate all requested calls against the registry. Execute a same-round independent batch and retain one result for each ID, including individual failures. A failed first tool must not erase a successful second result. Detect malformed/duplicate IDs and incomplete streams safely. Execute no partial streamed JSON.
4. Append the actual assistant request and a correctly correlated native result message, then ask the same task model for a final answer. Do not rerun tools merely because synthesis or transport retries. Count each actual SDK attempt, including retries and any later demos.
5. If the final response asks for more tools, show the one-round limit and unresolved dependency; do not execute another batch or hard-code a sequence. A no-tool response is allowed for clarification/non-data questions but does not satisfy the DB/calculator acceptance gates.
6. Stream real text and workflow progress. Mark interim/pre-tool text as draft; accept only a complete final response. For policy claims, validate final citation format against the chunks actually returned by `search_policies`. DB/calculator facts need honest tool provenance rather than fake Markdown chunk citations. The existing policy-only answer prompt cannot simply be reused for mixed sources: it explicitly forbids claiming a database was queried.
7. Save only successful canonical user/final-assistant exchanges. Do not leave unmatched tool blocks or rejected/interrupted drafts in successful session history. Preserve relevant local trace and combined usage separately. `/save`, `/load`, `/reset`, `/exit`, extraction and ingest retain their existing behavior.

The existing `_run_chat_skill` single-workflow restriction and direct local output are intentional for ingestion/extraction. Keep that contract separate from Challenge 6 business-tool batches; do not globally relax it or make local operations require a model. Activation uses explicit `--tools` on the existing ask path.

## 4. Offline tests and local end-to-end checks — before live inference

- Contract tests: schemas reject extra fields/wrong types/invalid IDs/filters; descriptions name actual capabilities. Assert every tool request has a trace entry and matching success/error response.
- Database/catalog tests: use isolated copies/temporary fixtures with real SQLite/CSV adapters, check exact stored values and totals with decimal-safe handling, verify read-only source hashes and all-row coverage. Update an isolated copy between calls to prove lookups use current source rather than model memory or indexed snapshots. Never alter canonical data or pricing-mismatch labels.
- Calculator tests: exact discount result and safe grammar/limits; prove no code execution. Test applicable half-up rounding independently from intermediate expression arithmetic and unit/currency labeling.
- Policy integration: use real cached embeddings/reranker/index read-only where available; verify source type filtering occurs before ranking, current/historical/comparison IDs and whole source evidence. Isolate any generated test index and preserve naive/advanced manifests. No hidden provider rewrite in a local tool test.
- Native-protocol tests with mocked SDK: direct answer, one tool, two calls, one call failing, invalid arguments, unknown tool, malformed/duplicate IDs, tool-order correlation, final no-text/truncation/error/interruption and a second tool request at synthesis. Preserve complete replay blocks; assert a second execution round never occurs.
- CLI/chat/session integration: explicit tool-enabled ask uses Kimi/Sugan consistently for both calls, including a slash workflow inside chat; natural conversation uses original/Sonnet for both native stages; the menu still has eight entries. Save/load/reset and rejected-citation persistence checks must use actual application paths.
- Guard both `boto3.client` and `boto3.session.Session.client` in offline suites. Add routing assertions and run appropriate C3/C4/C5 regressions without provider calls. Challenge 3 verifier/live batch stays paused. Do not report a mock as live Kimi support.

Offline/local tests are authorized. The subsequent bounded live allowance is exhausted; no further inference is authorized. Record actual commands, environment/source hashes, outputs, pass/fail and limitations in the main document when execution is authorized. Preserve failed attempts rather than replacing history with only passing runs.

## 5. Bounded real-provider acceptance and demos — D1/D2/D3

The later explicit approval bound original/Sonnet natural chat and Sugan/Kimi explicit workflows to Bedrock us-east-1, selected synthetic questions/results, 16 total attempts and 1,024 output tokens each. That allowance is now exhausted; any future run needs a new explicit cap and data/route scope. Prevent hidden SDK retry multiplication with a resumable counted ledger. Original/Sonnet and C5 ledgers remain unchanged; the previous 96 requests are exhausted, not a reusable allowance. No monetary estimate is available from current configuration.

Proposed representative cases (inputs only, **not results**):

| Gate | Planned typed input/observation |
| --- | --- |
| D1 known order | `Where is order MS-10422 right now?` → real `get_order`, final status/dates match a contemporaneous read-only SQL reference; no invented tracking/location |
| D2 calculator | `What is a 12% bulk discount on 340 units at ₹1,875 each?` → actual calculate trace and correct net ₹561,000; if policy is also requested, distinguish the policy's 10% tier from the user's hypothetical 12% |
| D3 missing order | A verified absent, syntactically valid order ID → structured not-found and graceful final answer, no invented record |
| B4 batch | Request order status and stock for an explicit known SKU in the same question → inspect actual model response for two tool uses in one batch; one provider selection is evidence, not a guarantee |
| Policy evidence | Ask a known/current/historical policy question → actual `search_policies` result and final citations match the returned versioned chunks |

Capture exact typed commands, tool calls/arguments/results, final streamed response, requests including retries, usage and failure states. A correct final number without a calculator call or a correct status without DB provenance does not pass. Tool descriptions cannot force a live model to issue a desired batch; retain outcomes honestly.

## 6. Optional stretch, required Break It and delivery

After core checks, optionally compare useful versus deliberately vague tool descriptions on fixed cases/model/settings with a separately approved budget. Record actual selection differences, including no degradation if observed; restore the useful description.

The exact Apex prompt was executed under the later bounded approval and is recorded in [NOTES.md](NOTES.md); canonical data was preserved without fixtures. On unchanged data, record absent Apex/promised-date/history and lack of a customer-order enumeration tool; that alone does not demonstrate dependent execution with populated data. No isolated Apex fixture is created under the current scope; preserve the missing-data limitation. Do not add an unapproved list-orders tool or make an agent loop to solve the prompt. Challenge 7 owns the repeated loop and later outbox draft tool.

`NOTES.md` now contains only the actual Break It prompt, actual terminal output and directly related limitation/learning. Main `challenge6.md` receives all requirements/decisions/stages, Build/Done When/Stretch demonstrations, test evidence, general failures and changes. Do not fabricate a transcript or duplicate actual captures in this plan. Any generated evidence/index/cache must remain distinct from source and follow user-approved Git visibility rules; the user explicitly requested `/challenges/challenge6/evidence/` be ignored, preserving every evidence file locally.

Delivery gate: all five Build items and three Done When checks evidenced, optional stretch labeled accurately, Break It observed rather than hard-coded away, and any provider/data/human limitations explicit. No further provider request, push or tag is authorized. The later explicit instruction permits a reviewed local commit.
