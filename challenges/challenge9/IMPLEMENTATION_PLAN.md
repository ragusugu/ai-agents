# Challenge 9 implementation plan — context engineering and memory

Prepared 1 December 2026 before application edits. Branch `ch09` starts at verified C8 checkpoint `6993a6ab4171ce40b84a721ef483584b40fcce0f`. Source: user-supplied PDF, physical pages 2 and 12, compared to `documents/references/source-extracted.txt`. No framework migration or later-challenge work.

**Latest scope/status, 1 December 2026:** the user reopened the sequential 15-challenge workflow, delegated the minimum necessary C9 live budget, then required **Kimi for everything in this work, without fallback**, including ordinary Desk conversation. Finish C9 acceptance before conditional commit/tag/non-force push and before creating `ch10`; do not plan later challenges in advance. Earlier local-only/publication pauses are historical. Implementation and the verified 170-test checkpoint remain; new Kimi configuration/replay/live-harness changes receive focused local tests before inference. Actual evidence lives in [challenge9.md](challenge9.md), failures/Break It in [NOTES.md](NOTES.md). No completed acceptance is inferred from authorization.

## Authorized Kimi-only live validation plan

**Current strict retest gate:** the previous 60-response run omitted the explicit final phrase; its false assertion stays immutable. Offline review ruled out an exact terminal replay. The latest delegated budget instruction authorizes one fresh strict-only run after all guards pass, with the literal requirement from step 1. All 51 C9 offline tests passed after the Windows persistence fix. `verify_strict.py --execute` uses a new ledger under the exact 60-call/350,000-token/USD 2.40/512-output/48,000-byte/1,200-second task/1,800-second overall limits. No retries/fallback or old-ledger extension. The fresh strict run passed all 17 checks in 80.626 seconds at USD 0.34542882; prior failures remain unchanged. Publication stays conditional on final scoped review; [main evidence](challenge9.md#real-long-task-result-and-acceptance-classification).

Safe configuration inspection resolves both chat/task to existing account alias `sugan`, model `us.moonshotai.kimi-k3.1`, region `us-east-1`. Saved `.env` changes only the public default model/chat selector; credentials and all unrelated bytes remain unchanged and untracked. Explicit ordinary CLI model overrides remain available; this harness rejects every non-Kimi identity before SDK transport.

The [official Kimi card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-moonshot-ai-kimi-k3-1-highspeed.html) verifies US-CRIS Standard rates (USD/million): uncached input **4.40**, output **22.00**, cache read **0.22**, cache write **5.50**. It documents implicit caching, unsupported explicit Converse controls, no CountTokens, and removal of prior reasoning for multi-turn Converse. The model-specific replay fix leaves other models' signatures intact. `reasoning_effort=none` is requested for cost control, but Converse's lack of parameter validation means no claim that it is honored until behavior is observed. No API migration or new credentials.

### Runnable commands and exact bounds

```powershell
# Safe plan/config display; creates no provider client or paid request.
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py
# Human-authorized execution only after offline guards pass.
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute
```

| Case | Maximum real SDK requests | Evidence criterion |
| --- | ---: | --- |
| Seed + stretch memory choice/audit | 3 | UPS stored as one operational preference; one audited entry; one-time note never stored |
| Irrelevant arithmetic | 1 | Answer 4 without customer-memory retrieval |
| Fresh relevant recall | 3 | Fresh MCP runtime, no old messages/preference in prompt; actual memory_read and UPS in answer |
| Long task | 60 | Real model chooses search, notes, 57 ordered synthetic checkpoint calls, then final at response 60 obeying step-1 token/no-send instruction; no substituted scripted choices |
| Implicit cache comparison | 3 | Identical request hashes; positive real cache-read counters on a later request and positive saving at verified rates; otherwise cache gate stays blocked |
| Cleanup Break It observation | 3 | Actual model calls and final answer recorded; only read-only fixture capabilities exposed |
| Code-location Break It observation | 3 | Actual model response identifies available execution boundary; no code/shell capability exposed |
| **Total first-pass ceiling** | **76** | No extra judge, retry, alternate provider or automatic paid retest |

Per request: output **512 tokens**, serialized request **≤48,000 UTF-8 bytes**, SDK read/stream deadline **60 seconds**. Global: **30 minutes**, **500,000 reported tokens**, **USD 3.00 reported-cost checkpoint**. Long-loop limit: 60 responses/1,200 seconds; other loop cases 180 seconds. The fresh durable ledger reserves before each SDK invocation and refuses concurrent use, altered bindings, per-case/total exhaustion, unknown usage or exceeded reservation. It records request hashes/sizes, response IDs/counters and costs, never raw private reasoning/credentials. Earlier challenge ledgers are preserved.

Input is limited to isolated synthetic checkpoint data, a small synthetic catalog/order summary and the scoped operational courier preference. No canonical orders/catalog/policies, historical user chat, credentials or private files enter inference. The long fixture changes only its own progress counter. Break It configurations exclude checkpoint/memory-write operations; there is no deletion, email sending or generated-code execution tool. Existing real process-kill evidence is reused without another paid run.

Expected first pass: roughly **USD 1–2.6**, depending on actual input/output and caching. At 5,000 input tokens/request, charging every input at the higher USD 5.50 cache-write rate plus all 512 outputs gives **USD 2.946064** for 76 calls; this is a scenario, not a guaranteed maximum. Next-call reservations use serialized bytes plus 2,048 as a conservative token estimate and the highest input rate. Tokenization is model-specific, and billing is provider-side: **the USD 3 checkpoint is not a hard AWS spend cap**. An in-flight call can exceed an estimate; missing/over-limit usage freezes further requests. Actual input/output/cache counters determine reported cost, distinct from an invoice, with taxes/service effects excluded. No CountTokens or pricing/authentication probe is billed separately.

Long-task flatness uses actual total reported input (uncached +cache read +cache write), with the mean of steps 50–59 no more than 1.5× steps 40–49; all 60 rows remain reviewable. Local baseline estimates stay separate. An early final, truncated stream, failed checkpoint sequence or missing token obeying instruction is a recorded failure, not success padded by the harness. Memory sessions are actual restarts on the same date, labeled synthetic “previous/today” roles; do not claim 24 hours elapsed. Cache misses/unsupported counters are not manufactured savings. Any required blocked gate prevents full-completion tagging/publication.

### Observed short-phase repair amendment

The first real phase used 15 requests/USD 0.09656944 at published rates. Arithmetic, implicit caching and read-only cleanup passed. Seed's three-response cap stopped before its requested write because Kimi used a notes step; recall therefore saw an empty store. The code Break It attempt ended on a failed resource read, with no code execution; its precise URI/cause is not asserted. Keep those actual failures.

Under the user's delegated necessary-budget authority, one explicit short amendment adds `seed_fix` ≤5 and `recall_fix` ≤3: **maximum total 84 requests**, with the **same USD 3/500,000-token/512-output/48,000-byte/30-minute guards**. The original 76-call binding and every request remain unchanged; a separate `repair_allowance` entry records the reason/caps. No code-observation or full-long-task paid rerun is included. Offline amendment guard passed before execution; it refuses repair calls without the explicit amendment and cannot stack it twice.

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --memory-repair --cases seed_fix recall_fix
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --cases long
```

### Observed long-task repair amendment

The first long run stopped after 27 real responses on the repeat guard: its first compaction caused the model to replay setup and old indexes. The fixture reached only index 12. Keep that failed report, native decisions and all usage. Add explicit completed/next-response state and same-task continuation guidance to compaction, then test locally.

One necessary fresh `long_fix` is bounded to 60 responses. At the exact observed checkpoint (50 settled cumulative requests /USD 0.25882010), retire **all** unused original/short-repair quotas and permit only this retest: **effective cumulative maximum 110 =50 observed +60 new**, with the same USD 3, 500,000 tokens, 30-minute and per-request guards. Original binding/records remain unchanged; an exact-checkpoint amendment records the reason and cannot stack. No additional full-task retry is authorized by this harness. This is minimum failure-derived retesting under the user's delegated budget, not a silent reset or a claim that the failed task passed.

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --long-repair --cases long_fix
```

## Architecture findings

`agent_loop/engine.py` owns the bounded native loop, native identity/replay, checkpoints, final acceptance and traces. It currently replays all messages and rejects results over 64 KB. `mcp_client/registry.py` publishes all discovered definitions; it validates remote schemas, trusted evidence and receipts before the loop sees results. `desk.py` selects the config-driven C8 path and persists only successful canonical text turns. `session.py` still has the earlier sliding history window. C8 has no persistent customer memory or compaction. No graph exists in this checkout; direct source inspection establishes these findings.

## Ordered implementation stages

1. **Plan/source gate:** verify refs, source requirements and contracts; create canonical main/notes records and root progress log. Complete before application edits.
2. **Local context artifacts:** durable bounded payload files with opaque handles, hash validation and byte-safe paged reads; run-local atomic `notes.md` scratchpad; no arbitrary filesystem access, code execution or replay/resume of effects.
3. **Context policy:** opt-in `--context-engineering` for `--agent --mcp-config`. A generic registry decorator supplies tool search, payload read and scratchpad tools. Search operates on discovered names/descriptions, returning only bounded selected schemas on the next step. Full metadata stays host-side. Preserve remote schema/auth/evidence validation and receipts before result reduction.
4. **Compaction/meter:** before requests, estimate UTF-8 serialized payload tokens separately for system, definitions, text/native history and tool results; include total and threshold. Ordinary continuations keep native blocks unchanged. Compaction of completed exchanges, or a schema change intersecting a signed prefix, starts a fresh generation with all stale native reasoning/replay removed. Pin the original question verbatim, summarize text extractively, preserve explicit scratchpad decisions/open items/IDs, and archive exact public text/call/result content behind handles. No model summarization calls or claim of semantic equivalence. Re-read notes after compaction. Bound artifacts/context and fail visibly if pinned material alone cannot fit. See the research gate for why retaining a signed tail is unsafe.
5. **Customer memory:** independent config-added stdio MCP server, SQLite durable read/write/update operations. Bind one customer outside model arguments; use optimistic revisions for update, transactional audit and explicit operational-preference allowlist. Never store raw emails, credentials, payment data or private reasoning. Retrieve only by an explicit tool call. No full memory dump in the prefix. Local stdio capability; no new unauthenticated HTTP surface.
6. **Caching/accounting:** explicit opt-in Bedrock cache checkpoints on stable system/tools, never on mutable scratchpad/history. Verify SDK request shapes locally; preserve all reported usage fields and four-rate accounting. Model support/minimums remain provider constraints; no fallback or invented cache hits. Add measured-payload before/after estimates and separately pending real cache savings.
7. **Validation and publication:** meaningful C9 unit/integration tests, real SDK memory restart and unfamiliar-tool runs, scripted 60-step stress and flatness comparison, actual child termination at step 25, C6/C7/C8 affected regressions, dependency/diff review. Publish local implementation only if these pass. Keep provider acceptance pending and do not create a completion tag prematurely.

## Exact source mapping and acceptance

The canonical [challenge9.md](challenge9.md) owns the Build/Done When/Stretch checklist and actual demos; [NOTES.md](NOTES.md) owns Break It/failures/learning. [PROGRESS_LOG.md](../../PROGRESS_LOG.md) records milestones.

| Requirement | Implementation / evidence gate |
| --- | --- |
| B1 Budget meter, four categories | Per-request trace and progress event; estimates clearly separate from provider counters; category sums tested |
| B2 Truncate, paginate, file summary and handle | Result envelope retains ok/error, length/hash and bounded preview; exact original persisted before replacement; offset/length/handle guards and reconstruction tests |
| B3 Threshold compaction, goal/decisions/open items/IDs, clear stale results | Whole exchange compaction and scratchpad carryover; original task pinned verbatim; exact archive fallback; signature/ID pairing and long-history tests |
| B4 Tools on demand | Initial generic control definitions only; unfamiliar tool search loads capped definitions; unloaded/invalid requests denied; no business routing in client |
| B5 Agent-updated notes.md, re-read after compaction | Bounded structured notes with decisions/open_items/ids; atomic writes; fresh file read injected as untrusted context after compaction |
| B6 Per-customer durable read/write/update, relevant retrieval | Actual SDK subprocess restart; isolation, duplicate write/conflict, revision/audit and forbidden-value tests |
| B7 Stable-prefix caching, measure saving | Actual Kimi implicit warm/cold counters/costs now observed; explicit Converse controls remain unsupported for Kimi |
| D1 60-step task obeys step-1 instruction | Fresh strict 60-response/57-checkpoint Kimi run passed exact final line; old failed trials preserved |
| D2 Step-50 tokens roughly flat | Local estimate baseline retained separately; final strict actual provider means 3,541.1 /3,881.4 |
| D3 Yesterday's courier preference used today | Actual fresh Kimi retrieval/use now observed; no literal elapsed 24-hour wait claimed |
| D4 Before/after cost table | Actual request-size estimates and explicit illustrative rates; no invented billing. Actual implicit cache counters/rates and cumulative USD 0.92240478 measured-usage table recorded |
| S1 Agent decides memory, audit, never-store rule | Actual UPS-only long-term audit; synthetic one-time note appeared in transient scratchpad, so stretch retention remains partial |
| Break It cleanup / code / kill / prompt lines | Actual Kimi cleanup answer and code resource-read failure recorded separately from scripted probes; no delete/code tool supplied; kill actual child at checkpoint 25 and inspect persisted artifacts; count real prompt lines |

## Risks and verification limits

- Extractive summaries can omit semantics. Preserve the original request, explicit structured notes and exact archives; label summaries as untrusted incomplete excerpts and require fetching before exact claims. Never claim deterministic compaction proves model recall.
- Native blocks must not be edited or separated from their result pair. Archive text/results only, never persist private native reasoning; drop whole old native pairs from active replay only after completion.
- Prompt cache eligibility is model/API/region dependent. AWS documentation and installed botocore shapes support explicit checkpoints, but only real response counters establish a hit. User must authorize bounded paid validation separately.
- Persistent memory is untrusted scoped data, not authorization. A closed preference vocabulary deliberately limits retention; this is not a general PII detector. Customer binding is local configuration, not production tenant authentication.
- Hard process termination does not create a successful conversation turn or safe automatic resume. Atomic notes/artifacts/SQLite and existing receipts aid inspection; remote uncertain effects still need inspection before a new run.
- Runtime cumulative token/cost checkpoints remain reported-usage checkpoints; local per-request estimates are not strict provider token limits. Defaults and explicit upper bounds prevent silent unbounded loops.

## Provider acceptance proposal to prepare after local validation

Do not spend an old C8 budget. Prepare an explicit fixed-call cold/warm cache check and a bounded 60-step acceptance task, with selected model/region, per-call output reservation, timeout, cumulative token/cost checkpoints and exact stop criteria. The request must distinguish maximum SDK calls from local tools and potential final-call input overrun. Await explicit authorization before execution. No completion tag until required acceptance is observed.

## Research gate — completed before application edits

### Supported facts and consequences

1. **Signed thinking binds the prefix.** [AWS Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html) requires signatures and preceding messages unchanged. [Claude preserved thinking](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking) and its [tool-use example](https://platform.claude.com/cookbook/extended-thinking-extended-thinking-with-tool-use) additionally describe tool/system prefix binding on Sonnet 5.5. Merely retaining a recent signed block after editing older messages or tool definitions is unsafe. **Revision to stage 4:** ordinary continuations replay every recent block unchanged. If compaction or schema selection changes a prefix containing reasoning, start a fresh generation with **all native reasoning/replay removed**, exact original task, bounded extractive state, structured notes and archive handles. Never send a signature from the old prefix with the new one. Host call-ID uniqueness, repeat counters, receipts, deadline and usage remain continuous across generations. This costs reasoning continuity; local tests must cover both unchanged replay and intentional fresh-generation boundaries. No paid provider support is assumed for edited signed contexts.
2. **Tokens are model-specific.** [CountTokens](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_CountTokens.html) can count compatible model inputs remotely; it is not a local tokenizer or a universal context-window guarantee. Installed botocore exposes it, but no network call is part of local research. The local meter uses serialized UTF-8 byte length /4, rounded up **per category**, including reasoning/native argument bytes in history. It is an estimate, particularly unreliable for code/multilingual text, and cannot enforce a provider context limit. Keep the existing 1 MB native-payload guard and explicit cumulative reported-usage checkpoint. Include output reservation when evaluating the local threshold. Oversized pinned material fails before inference rather than silently truncating instructions.
3. **Cache support is not uniform.** [AWS caching](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html) currently lists Sonnet 5.5 explicit checkpoints in system/messages/tools, minimum 512 tokens; it does not establish explicit Converse caching for Kimi. Therefore `--agent-cache` is opt-in and initially restricted to the verified Sonnet 5.5 model identity (including inference-profile prefixes), with no model substitution. Set default-TTL system and final-tool checkpoints only. Loaded definitions stay deterministically sorted; search changes invalidate the tool-prefix cache naturally. No system padding merely to reach a minimum. Cache creation/read is established only by returned counters, not by sending a checkpoint.
4. **Usage categories stay separate.** AWS cache documentation and [TokenUsage](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_TokenUsage.html) describe uncached/cache-read/cache-write/output counters. Existing `usage_charge` and `price_charge` sum the four categories without double-counting totalTokens/reasoning. Preserve raw usage in traces. Compare an uncached counterfactual for exactly the same reported input versus actual four-rate usage only when caller-supplied model-bound prices exist; otherwise report token counts and no monetary saving. Synthetic arithmetic tests are not live savings.
5. **MCP discovery paging differs from payload paging.** [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) uses opaque `nextCursor` in `tools/list`; result schemas and isError must remain validated. Current Connections already limits 100 pages/1000 entries and rejects cursor cycles; registry validates schemas and refreshed signatures, independently of model selection. Keep all that. C9 search selects from the host's already validated discovered metadata; it does not synthesize schemas or bypass allowlists. A bounded search offset pages search matches; local opaque payload handles page exact JSON text, never arbitrary paths or MCP cursor reinterpretation.

### Current data/control-flow evidence

- `desk._cmd_chat_session` appends the tentative user input then calls `trim_history` **before** `_agent_run`. Failure restores `prior_messages`; success appends only canonical answer text. `/save` stores those canonical exchanges, `/load` supplies them, `/reset` closes MCP and clears transient history. For opt-in C9, bypass pre-run sliding deletion so the context layer can archive/summarize accepted exchanges first. Preserve existing behavior outside C9 and the save/load JSON format; no persistent native reasoning. Successful C9 session text may grow on disk, bounded at request time rather than destructively pretrimmed. Memory is independent of `/reset` and explicit `/load`.
- `MCPRegistry.execute` checks input defaults/schema, refreshed schema signature, result schema/media, and trusted hash/snapshot/effect metadata; `observe` yields fatal state; `validate_final` checks returned evidence citation IDs. C9 reduces the **model-facing** result only after those checks and observation, leaving full host evidence/receipts intact. Per-operation audit entries and originals survive compaction. No authorization is derived from a summary or memory fact.
- No canonical stable customer-ID authority exists in chat state: source tools use exact customer strings. Do not guess an identity from conversation or add a model-selectable cross-customer argument. Bind the new memory MCP process to an explicit local `--customer` slug in config and hash that scope for SQLite partitioning. Two processes/scopes sharing the database must not read/update one another's data. This is development capability isolation; production tenant identity is later scope.
- `Connections` reuses one task-owned async session, enforces remaining timeout and disables blind effect retry; close/reset/exit clean up. Draft files have recoverable receipts; audit failures fail acceptance. Preserve these boundaries. After a hard kill, inspect artifacts/receipts and SQLite; do not automatically replay writes or claim task completion.

### Alternatives considered

| Approach | Decision and reason |
| --- | --- |
| Native provider context-editing/compaction API | Deferred: model/API-specific behavior and extra inference cost; does not fit both configured providers without a new tested adapter |
| Model-written semantic summaries | Deferred: adds paid calls, budgets and hallucination/verification requirements. Deterministic labeled excerpts plus explicit notes and exact archives fit authorized local implementation; quality remains a live acceptance gap |
| Drop oldest messages / keep signed tail | Rejected: loses goal/details and can invalidate signed-prefix binding |
| Full fresh generation at every step | Rejected: unnecessary loss of reasoning/cache reuse. Rebase only on compaction or a selected-schema change that intersects signed history |
| Put customer memory in system prompt/global JSON | Rejected: dumps unrelated/private data, changes stable prefix, weak concurrent update integrity and scope isolation |
| Scoped stdio SQLite memory server | Selected: config-only generic discovery, transactional revision/audit, crash durability, independent restart, no unauthenticated HTTP endpoint |
| Unlimited free-text customer facts | Rejected for this implementation: never-store guarantees are not possible with a keyword detector. Closed operational fields/values allow courier/contact-channel/delivery-window preferences without raw messages, addresses, payment or credentials |
| Provider tool-search feature | Deferred: model-specific; local lexical ranked search over MCP metadata keeps the C8 generic contract and is directly testable |

### Tests derived from research

- Paired native call/result IDs and multiple calls, duplicate IDs after rebase, unchanged signed replay versus complete signature-free rebase on schema/compaction change; no reasoning persisted to archives.
- Huge original task/notes/schema, UTF-8 page reconstruction, last page/empty page, invalid/foreign/traversal handle, edited artifact hash, failed atomic writes; visible fail before further work.
- Threshold reached by definitions/history/results; four meter categories sum, step-50 bounded sawtooth versus baseline slope; no hidden summarizer or provider counting calls.
- Search no matches/paged matches/cap/eviction/unloaded name/schema rejection; changing remote schemas still fails through original registry.
- Memory same-scope restart/different-scope isolation, duplicate create, stale update, concurrent revision conflict, closed-value rejection, atomic audit with no forbidden payload, explicit reads only, no reset deletion.
- Cache request shape/default off/unsupported-model rejection/stable prefix sorted/usage counterfactual arithmetic, stream error metadata retained by existing contract.
- Actual kill at step 25: persisted notes, committed memory/audit, complete payload artifacts, no accepted-success marker or auto-resume; abandoned temp files have no valid handles.

Research limitations: no live inference/CountTokens calls and no exact local tokenizer for configured models. Source docs were checked 1 December 2026; provider/model behavior can change. Tests establish host invariants, not perfect summaries, model obedience or all possible secret detection.

## Implemented ownership and verification closeout

| Owner | Final local responsibility |
| --- | --- |
| `src/context_engineering/artifacts.py` | Atomic notes/artifacts, content hashes, explicit storage bounds, run-scoped exact Unicode-character paging |
| `src/context_engineering/policy.py` | Generic decorator: three controls, bounded schema selection, estimated category meter, labeled extractive generation state, model-facing result reduction and cache counterfactual |
| `src/context_engineering/memory.py` | Customer-scope partitioning, transactional preference revisions/audit, explicit connection close and closed operational values |
| `src/context_engineering/memory_server.py` | Config-added stdio capability, strict canonical input/output schemas, host-owned provenance; no model-selectable customer or unauthenticated HTTP |
| `src/agent_loop/engine.py` | Optional context hooks inside the existing bounded loop; retains host IDs/budgets/evidence across generations; accounts executed operations before possible archive failure |
| `src/model.py`, `src/desk.py` | Default-off exact-model cache controls, validated C9 flags, preserved accepted history/save/load/reset and rejected-draft rollback |
| `challenges/challenge9/` | Reproducible guarded tests, real SDK/scripted stress/memory/Desk/crash demos, sanitized example config and canonical evidence records |

Local source contracts remain: no business schemas/names/dispatch in the generic context or MCP path; C8 schema/evidence/source/effect checks run before reduction; server scopes and draft receipts are unchanged; no email sending/code/deletion tool added. C3 schema bridge/verifier pause, older data/index/model caches, eight commands and dark terminal presentation are unchanged.

Resume hardening adds three crash-outcome tests and an archive-failure accounting test; strict source provenance, non-recursive page reading and cache-model lookalike rejection have targeted checks. Ordinary demos and full counts belong in the main record, not duplicated here. The canonical notebook records why earlier failed runs are not acceptance evidence. Completion remains bounded by the unrun provider gates; no local test replaces them.

## Remaining strict retest decision (no further paid work here)

The [local reconstruction assessment](evidence/kimi-live-20261201/terminal-review/assessment.json) did not match the saved terminal request hash (419-byte size difference). Exact unchanged-state replay is not verified. A one-call reinforced-format follow-up could diagnose final wording, but would repeat the marker near the end and cannot replace the original 60-response gate. No such call was made.

The smallest unambiguous strict-gate path is a fresh 60-response run with the same expected line and an explicit literal instruction from step 1. [Prepared question](evidence/kimi-live-20261201/terminal-review/fresh-strict-question.txt). New scoped limits proposed: 60 calls/512 output/48,000 serialized bytes per request; 350,000 reported tokens, USD 2.40 cost checkpoint, 1,200-second task/1,800-second overall; Kimi only, no retries/fallback. Expected from the prior comparable task about USD 0.32–0.50; checkpoint is not an AWS hard bill cap. Old 110-request ledger stays preserved/exhausted. The delegated necessary-budget authorization now covers this single fresh retest; require all original conditions plus literal final line before conditional publication.

## Primary sources

- [AWS prompt caching](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html): stable prefix, model-specific minimums/fields and real response cache counters; checked 1 December 2026.
- Installed botocore Bedrock Runtime service model: `CachePointBlock`, `SystemContentBlock` and `Tool` support checked locally before implementation.

Strict runner: `verify_strict.py` (plan only by default), exact literal-final check and strict-only durable ledger. No old-ledger extension; conditional publication only after all strict/offline/source gates pass.

## Publication checkpoint

Required acceptance and final source/document review passed. Implementation `5ccde915e6dc7996f9a3a4f0e85b1f364706fbec` and annotated `ch09` tag were non-force pushed to the verified GitHub origin; branch and peeled tag matched that checkpoint. The final publication-log documentation commit follows without retagging. C10 was not started.
