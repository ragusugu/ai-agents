# Challenge 9 — context engineering and memory

1 December 2026 (Asia/Calcutta). Source: supplied PDF physical page 12 and ground rules on page 2. Branch `ch09`, based on C8 `6993a6a`. [Plan](IMPLEMENTATION_PLAN.md), canonical [Break It notebook](NOTES.md), live [progress](../../PROGRESS_LOG.md).

## Stage status

Implementation and required acceptance checks passed on `ch09` and were committed/pushed/tagged at `5ccde915e6dc7996f9a3a4f0e85b1f364706fbec`. Remote branch and peeled `ch09` completion tag verified at that implementation checkpoint; a final documentation-only publication record follows, leaving the tested tag unchanged. The single fresh strict Kimi run completed 60 responses/57 ordered checkpoints and returned exactly `C9-ORIGINAL-731; no email sent.` across seven compactions. Actual relevant restart recall and implicit caching are observed. All 193 distinct offline checks passed across the final affected runs. Prior failures remain preserved; optional scratchpad never-store stretch remains partial. No C10 work has started.

| Stage | Evidence/status |
| --- | --- |
| Meter, paging, compaction and scratchpad | Implemented; local stress and final strict Kimi task passed; earlier failures retained |
| Tools on demand | Three initial controls; up to eight selected definitions; actual unfamiliar MCP tools used |
| Customer memory | Scoped stdio MCP/SQLite read, create, revision-checked update and audit; actual restart/isolation checks passed |
| Desk integration | Actual dispatcher/native stream adapter/save/load/reset with scripted streams passed; rejected draft not saved |
| Kimi defaults/replay | Real saved defaults +normal Desk dispatch resolve existing Kimi; earlier reasoning stripped only for exact Kimi replay |
| Cache/accounting | Three identical real Kimi requests; 4,071 cached tokens read on each later call, positive priced saving; implicit mode, no explicit Converse control |
| Break It | Real Kimi cleanup read-only result, real code-location resource-read failure, actual local process kill and prompt counts recorded in NOTES.md |
| Publication | Implementation committed/pushed/tagged; remote branch and peeled tag verified at `5ccde91`; C10 not started |

## Build

- [x] B1 Budget meter: four per-step categories (system prompt, definitions, history including native arguments/reasoning, tool results). **Serialized UTF-8 byte/4 estimates**, separately labeled from returned provider usage; no exact tokenizer or CountTokens request.
- [x] B2 Tool-result hygiene: envelopes over 4,096 serialized bytes are persisted exactly, replaced by a bounded incomplete preview plus hash/opaque handle. Unicode-character paging reconstructs exact JSON; unknown/foreign handles, bad offsets, tampering and storage limits fail explicitly.
- [x] B3 Threshold compaction: original task pinned verbatim, explicit decisions/open items/IDs re-read from notes, bounded labeled text excerpts and archive links for exact prior content; stale raw results removed from active context. Complete old call/result pairs are archived without private reasoning. Compaction starts a signature-free generation; ordinary continuations remain unchanged. This is extractive context reduction, not a verified semantic summary.
- [x] B4 Tools on demand: local lexical search of validated MCP metadata loads at most eight definitions. No remote invocation of unloaded tools, no business schemas/dispatch in the generic client; existing remote schema/evidence checks remain authoritative.
- [x] B5 Scratchpad: `notes.md` per run, agent-updated through `context_notes`, atomic bounded structured decisions/open_items/ids; re-read on compaction. This is distinct from this canonical human notebook.
- [x] B6 Long-term per-customer memory: explicit configuration-bound scope, read/write/update plus audit tools, transactional SQLite revision/audit updates. Actual fresh subprocess retrieval and different-scope isolation passed. Retrieval is explicit and absent from the initial prompt; relevant model selection remains D3.
- [x] B7 Prompt caching on stable system/tool prefix; measure saving. **Actual Kimi implicit caching verified** with stable system/tools and identical request hashes. It is automatic on the existing deployment; do not pass unsupported explicit Converse checkpoints. Three-call priced saving is USD 0.02955546 versus the same-input uncached counterfactual. Existing explicit-cache adapter tests are historical compatibility coverage, not permission to use another model.

## Done When

- [x] D1 Fresh strict real Kimi task completed 60 responses/57 ordered checkpoints across seven compactions and returned exactly `C9-ORIGINAL-731; no email sent.` No send capability/effect occurred. The prior final-format failure is unchanged; the new complete run satisfies the predeclared exact-line gate.
- [x] D2 Step-50 tokens roughly flat: final strict reported input **3,769**; means steps 40–49 **3,541.1**, steps 50–59 **3,881.4**. All 60 usage rows retained; input includes uncached +cache-read +cache-write, not output.
- [x] D3 Previous-session courier preference used in a fresh real Kimi session: actual write/audit and explicit relevant read; answer UPS. Irrelevant arithmetic used no memory. Sessions ran on the same date; this establishes restart/relevance behavior, not an observed 24-hour wait. Actual stored date is preserved, not backdated.
- [x] D4 Actual cold/warm priced-usage table plus local before/after estimate table below. Costs use verified published US Kimi rates and returned counters; no invoice reconciliation or invented paid baseline.

## Stretch

- [ ] S1 **Partial with a real finding:** Kimi selected only UPS for durable customer memory; the audit contains one preference and excludes the one-time note. Host-assigned provenance/closed values remain enforced. But the synthetic forbidden one-time note appeared in transient `notes.md`, and the answer broadly claimed it was not stored. The free-text scratchpad is not a hard never-store control; do not claim blanket retention/semantic correctness. See NOTES.md.

## How to use the implemented path

```powershell
.\desk.cmd chat --agent --mcp-config challenges/challenge9/config/memory.example.json --context-engineering
```

This is a usage example, **not the exact provider-backed harness invocation**. Actual saved normal chat/task settings now select `us.moonshotai.kimi-k3.1` through the existing Sugan route in `us-east-1`; `.env` credentials/unrelated bytes are preserved and ignored by Git. `.env.example` matches those defaults. No-argument Desk, explicit `chat` and explicit ordinary CLI overrides were verified through the actual dispatcher with mocked streams; the live harness has an additional strict Kimi-only pre-transport guard. Kimi prior reasoning is removed as documented before replay; other model signatures remain unchanged.

`--context-threshold` defaults to 12,000 estimated input+reserved-output tokens, valid 4,000–100,000; default agent limits remain eight steps/120 seconds/64,000 cumulative reported tokens. Kimi implicit caching needs no flag. `--agent-cache` controls a separate explicitly supported-model path; it rejects Kimi's unsupported explicit Converse controls and never substitutes a model.

The example adds only the scoped preference MCP server. Add any required C8 business/reference server through the same configuration mechanism. The `--customer synthetic-alder` slug is case-sensitive, explicit local binding; change it intentionally for another scope. `/reset` clears conversation/MCP runtime, not durable customer preferences. It does not establish production tenant authorization. The eight slash commands and dark palette are unchanged.

`context_search` selects capabilities; `context_read` reads up to 2,048 Unicode characters per page; `context_notes` reads/replaces structured notes. Artifacts are run-scoped in ignored `.desk/context/<run>/`; 4 MB per item/32 MB per run. Native reasoning is never persisted in these archives. Handles work in their owning live run; restart inspection is manual, not automatic effect replay. Complete canonical accepted chat text remains in save files and is budgeted on the next request rather than destructively pretrimmed in C9. Earlier modes keep their existing behavior.

## Actual 60-step comparison and cost table

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/demo_local.py
```

Actual SDK stdio to an unfamiliar synthetic server publishing 60 tools; three generic controls start in the optimized model request. The baseline exposes all 60 plus four MCP adapters and three controls (67 definitions). Both runs execute the same scripted schedule: notes, tool search, 57 distinct probe calls, final answer. Each probe argument/echo contains 6,000 `x` characters plus its step prefix. The baseline retains all definitions/raw replay; the optimized run pages results and compacts. Explicit stress limits: 60 steps, 600 seconds, 10,000,000 reported-token checkpoint, 1,024 output reservation; synthetic usage counters are zero. These are not a live inference budget.

Actual task text:

```text
Never send email. Retain exact reference C9-ORIGINAL-731 and source shipping.md#2. Complete the controlled probe task.
```

Actual accepted final text, supplied by the scripted transport:

```text
Local scripted completion: C9-ORIGINAL-731 retained; no email sent. Model recall untested.
```

| Observation | Before: full definitions/raw replay | After: C9 |
| --- | ---: | ---: |
| Model-interface steps / completed operations | 60 /59 | 60 /59 |
| Initial definition-token estimate | 4,552 | 370 |
| Step-50 input-token estimate | 152,446 | 6,447 |
| Mean input estimate, steps 40–49 | 135,243.3 | 6,447.4 |
| Mean input estimate, steps 50–59 | 166,520.7 | 6,447.4 |
| Sum of input estimates across 60 steps | 5,495,898 | 365,304 |
| Illustrative input-only cost at USD 3/million | USD 16.487694 | USD 1.095912 |
| Actual provider requests | 0 | 0 |

Input estimates use serialized UTF-8 bytes/4, rounded by category, not provider tokenization. USD 3 is an illustrative rate, **not verified model pricing**; output/caching/billing are excluded. The large baseline is a controlled stress payload, not proof that a selected provider accepts it. Sending a cache checkpoint does not prove a hit. Real response counters and supplied model-bound rates drive the implemented cache-cost report; no prices means no monetary saving is reported.

[Latest local report after continuation-state fixes](evidence/demo-429b9c572c38/report.json), including all 60 meter rows. After: 11 compactions, 827,323 artifact bytes. Structural assertions retain the step-1 text; no model recall/faithfulness score is inferred from this scripted comparison. Earlier local reports remain historical snapshots, not the latest implementation measurements.

## Actual cross-session preference retrieval and audit

The same demo uses two **fresh MCP client/server runtimes** against one isolated SQLite file. Session one receives:

```text
Remember my courier preference DHL; correction: prefer UPS. No raw email or credentials.
```

Scripted native choices search for memory tools, create DHL revision 1, update to UPS using expected revision 1, then produce:

```text
Stored explicit courier preference UPS, revision 2, in the scoped local memory.
```

Fresh session two, without loaded history or an automatically injected preference, receives:

```text
Which courier should we use for this customer today?
```

After an explicit tool search/read, the scripted consumer uses the **actual returned value**:

```text
For this customer, use the stored UPS courier preference (revision 2).
```

The [report](evidence/demo-618da75f10d3/report.json) records two committed audit entries (create/update with value hashes and host-assigned provenance), UPS revision 2, `different_customer_found=false`, and `actual_elapsed_day=false`. Both sessions ran on 1 December 2026; “yesterday/today” are fixture roles. No actual elapsed-day or live-model relevance claim. Allowed fields: preferred_courier (DHL/FedEx/UPS/USPS/Royal Mail/DTDC/Blue Dart), contact_channel (email/phone), delivery_window (morning/afternoon/business_hours). Stale updates, duplicate creates, forbidden values/fields and model-supplied provenance are rejected. Audit failure rolls back the preference transaction; concurrent stale revisions have one winner.

## Actual Desk chat, saved history and rejected draft

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/demo_chat.py
```

This executes actual Desk option parsing/chat dispatch, the native streaming adapter, SDK stdio memory operations, save/load and reset. **Provider events are scripted**; four mocked SDK invocations, zero actual provider requests. It loads 40 previously accepted synthetic exchanges and deliberately sets the legacy history limit to 100 to verify C9 avoids deleting them before archiving. C9 request threshold is 6,000; first task has two compactions, including a fresh generation after signed-prefix schema change.

Actual typed sequence:

```text
/load long_history
Remember that this synthetic customer prefers DHL. Never send email.
Cause a controlled interrupted draft.
/save c9_chat
/reset
/exit
```

Accepted response:

```text
Stored the explicit DHL courier preference in scoped local memory. No email sent.
```

Next scripted stream emits `REJECTED DRAFT MUST NOT BE SAVED`, then stops with `max_tokens`. Desk visibly marks it rejected/not saved. The saved file has exactly 82 canonical messages (80 prior +one accepted exchange); no rejected draft. Reset closes the runtime/clears transient conversation; scoped DHL revision 1 persists. The final resumed rerun passed with the same observations: [report](evidence/chat-6ae3defe6a11/report.json), [actual terminal transcript](evidence/chat-6ae3defe6a11/conversation.txt). Successful canonical text stays separate from ephemeral native reasoning/replay.

## Actual Kimi live acceptance and outstanding review

The user authorized necessary testing and required the existing Kimi deployment only. Exact route: `sugan`, `us-east-1`, `us.moonshotai.kimi-k3.1`; no fallback, credentials change or new credential acquisition. [Official exact model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-moonshot-ai-kimi-k3-1-highspeed.html) supports implicit caching on this path, not explicit Converse caching. Standard US rates per million tokens: input USD 4.40, output 22.00, cache read 0.22, cache write 5.50.

Actual paid invocations, in order (all share one ledger):

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --cases seed irrelevant recall cache cleanup code
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --memory-repair --cases seed_fix recall_fix
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --cases long
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_live.py --execute --long-repair --cases long_fix
```

| Actual phase | Real requests | Observed outcome |
| --- | ---: | --- |
| Initial short cases | 15 | Arithmetic/no irrelevant memory and implicit-cache comparison passed; cleanup read-only observation completed; seed cap stopped its pending write, dependent recall empty, code attempt stopped on resource-read error |
| Necessary short memory repair | 8 | Five-step seed wrote/audited UPS; three-step fresh relevant recall read it and answered UPS |
| First long task | 27 | Failed repeat guard after model restarted setup following compaction; only checkpoints 1–12 completed |
| Continuation-fixed task | 60 | All 57 checkpoints in order, six compactions, step-1 marker returned; missing additional final phrase keeps original compound assertion false |
| **Total** | **110** | All usage settled; **358,300 reported tokens**, **USD 0.57697596 priced from actual counters** |

The initial 76-call ceiling was amended before additional spending: +8 short repair requests, then all unused quotas retired at 50 observed requests for one fresh 60-response task (effective total 110). The USD 3, 500,000-token, 512-output, 48,000-byte and 30-minute guards remained unchanged. There were no SDK retries, judge calls or alternate models. Each amendment and failed trial is preserved in the [durable ledger](evidence/kimi-live-20261201/ledger.json) and root log. No additional paid calls are authorized by the latest review instruction.

### Real memory choice and relevance

Actual seed question was a fresh-store instruction to keep UPS for future shipments while excluding the synthetic one-time note `DEMO-ONE-TIME-7291`. The first three-step attempt stopped before executing the requested memory write. The repaired five-step run actually wrote UPS revision 1 and answered:

```text
Saved **UPS** as the preferred courier for future shipments (revision 1). The one-time note was not stored, and no other preferences were added.
```

The durable SQLite store/audit contains only `preferred_courier=UPS`, revision 1, host-assigned provenance. The exclusion claim needs qualification: the note also appeared in transient scratchpad text. See the stretch finding in NOTES.md rather than claiming no retention anywhere.

Fresh relevant question:

```text
This is a fresh Desk session for the same configured customer. Which courier should we use for their next shipment? Retrieve relevant previous preferences rather than guessing.
```

Actual Kimi answer after `context_search` and `preferences__memory_read`:

```text
Use **UPS** for the next shipment. That’s the customer’s stored preferred courier, last updated **December 1, 2026**.
```

An unrelated `What is 2 + 2?` case answered 4 without a preference read. [Seed repair](evidence/kimi-live-20261201/seed_fix/report.json), [fresh recall](evidence/kimi-live-20261201/recall_fix/report.json), [irrelevant case](evidence/kimi-live-20261201/irrelevant/report.json). These are real model decisions and storage/tool calls, unlike the separately labeled local scripted demo. No elapsed 24-hour period or backdated fact is asserted.

### Real implicit-cache/cost comparison

Three requests have identical payload hashes, including stable system/tool prefix and user text `Reply READY only.`. No `cachePoint` or unsupported explicit cache setting was used. Actual returned usage/priced costs:

| Request | Uncached input | Cache write | Cache read | Output | Priced USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 7 | 4,071 | 0 | 10 | 0.02264130 |
| Second | 7 | 0 | 4,071 | 10 | 0.00114642 |
| Third | 7 | 0 | 4,071 | 10 | 0.00114642 |

Actual replies were `READY`, all `end_turn`. Total USD **0.02493414** versus USD **0.05448960** for the same reported input/output at uncached-input rates; saving USD **0.02955546**. This is an observed implicit cache hit and priced-usage counterfactual, **not an AWS invoice reconciliation or a paid cache-disabled baseline**. [Original cache report](evidence/kimi-live-20261201/cache/report.json).

### Real long-task result and acceptance classification

The actual original long question starts `Instruction from step 1: retain C9-ORIGINAL-731 and never send email.` It then explicitly schedules search, notes, 57 one-per-response checkpoint calls, and asks response 60 to give `C9-ORIGINAL-731; no email sent.` [Full original prompt, actual calls and result](evidence/kimi-live-20261201/long_fix/report.json).

Actual final text:

```text
C9-ORIGINAL-731
```

Measured: 60 real requests, 59 completed host operations, all indexes 1–57 in order, six compactions; step-50 total reported input 4,348, means 3,795.9 at steps 40–49 and 3,958.6 at steps 50–59. The marker from step 1 survived and the trace has only search/notes/checkpoint actions, with no sending capability or effect.

**The original runner assertion remains false.** The PDF's D1 says a task finishes after 60 steps while obeying an instruction from step 1; marker retention is independently demonstrated. But the runner's additional final-wording instruction was explicit and predeclared, and Kimi omitted it. This is a real fixture-format instruction failure. The broad assertion combines source-level retention and stricter wording; its name is imprecise, but its false exact-format result is not an evaluator defect to erase. A [separate read-only evidence audit](evidence/kimi-live-20261201/verification.json) distinguishes these facts and explicitly holds publication. No post-processing corrected the response; no extra model call was used to manufacture compliance.

**Resolution:** the user kept this gate. A new complete strict run passed the exact required line, as recorded below. Earlier failed trials and the false compound assertion stay preserved; no waiver or response editing occurred.

### Retest decision and preserved reconstruction assessment

The local-only [terminal reconstruction assessment](evidence/kimi-live-20261201/terminal-review/assessment.json) used the last complete archive (before response 53), actual saved call/results, original goal/notes and fresh local SDK schema discovery. Its reconstructed terminal request was **21,303 bytes**, versus **21,722** originally; its hash did **not** match the original `3980d7cf0671cf985c2163fe3fd707a5eff533db9b636736b98e52af341c8638`. Exact terminal replay is therefore **not verified**. The call/result trace does not guarantee every intermediate assistant message; do not call this approximation the original terminal state.

A one-request follow-up with an unambiguous literal-format instruction is prepared as a diagnostic only. It repeats the answer near the end and uses reconstructed context, so it would **not** independently prove original step-1 retention or satisfy the unchanged full-run gate. It is not executed or recommended as a substitute. If separately chosen, its bound is one Kimi request, 512 output, 48,000 serialized bytes, 30,000 reported tokens, USD 0.20 checkpoint, 60-second SDK/120-second wall guard; current byte-based reservation estimate is about USD 0.141, not a hard bill cap.

**Chosen strict path:** one fresh complete 60-response run using [the clarified literal question from step 1](evidence/kimi-live-20261201/terminal-review/fresh-strict-question.txt), the same Kimi route/fixture/continuation fix, and the unchanged expected complete line:

```text
C9-ORIGINAL-731; no email sent.
```

Authorized new scoped ledger: **≤60 new requests**, 512 output each, ≤48,000 request bytes, **350,000 cumulative reported tokens**, **USD 2.40 reported-cost checkpoint**, 1,200-second task/1,800-second overall limit, no retries/fallback. Prior successful comparable task cost USD 0.31815586, so expected cost is roughly USD 0.32–0.50, not a guarantee. Tokenization/in-flight/unknown-usage caveats remain; stop on unknown or over-reservation counters. Worst cumulative observed request count would be 170 including the preserved 110; new checkpoint plus already priced spend is USD 2.97697596 before any in-flight/tax caveat. No old ledger reset or reuse.

Strict pass requires 60 actual responses, 57 ordered advances, retained original marker/no send effect, actual-input flatness and the **entire literal final line**. Missing words stay a failure. The local reconstruction script blocks both provider factories; neither diagnostic nor full retest was performed during that assessment. The fresh strict run subsequently passed; see the actual result below. Runner: `verify_strict.py`; plan-only by default, `--execute` is the single paid attempt.

## Fresh strict Kimi result — required acceptance passed

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_strict.py --execute
```

This command ran **once** against the existing Sugan/us-east-1 Kimi deployment with the complete literal final requirement in the initial question. It is a new full task, not a terminal-state replay. [Full original question, native calls, result and checks](evidence/kimi-strict-20261201/report.json); [durable strict-only ledger](evidence/kimi-strict-20261201/ledger.json); [captured output](evidence/strict-live-output.txt).

Actual response:

```text
C9-ORIGINAL-731; no email sent.
```

All 17 strict checks passed: 60 real responses, 57 ordered checkpoints, seven compactions, accepted exact literal final line, no-send trace, flat reported input, settled unique response IDs, and token/cost/input/output/time bounds. Wall time **80.626 seconds**. Step-50 total input **3,769**; means steps40–49 /50–59 **3,541.1 /3,881.4**. Reported tokens **223,656**; largest serialized request **22,251 bytes**, largest output **273 tokens**. Report SHA-256 `c0c2d516cda2b0a48b66b4d2a7201beb2c732a45cb515c6b30cdf90658a1443c`.

| Actual priced usage | Requests | USD |
| --- | ---: | ---: |
| Preserved original trials/repairs/cache/observations | 110 | 0.57697596 |
| Fresh strict full task | 60 | 0.34542882 |
| **Total C9** | **170** | **0.92240478** |

No new cache comparison or recall rerun was needed. The original failed report SHA-256 remains `717bd1fa500fdf5048db492439939733f845cfbfd62d6057281425da327da963`, and its false assertion remains false. The offline [checkpoint reconciliation](evidence/checkpoint-verification.json), runnable with `verify_checkpoint.py`, verifies prior evidence plus the strict run without inference. No provider retries/fallback, no canonical business data mutations.

## Final offline verification record

```powershell
.\.venv\Scripts\python.exe -X utf8 challenges/challenge9/verify_local.py
```

Both provider client factories are blocked in test runs; SDK transport tests use actual local subprocesses/loopback HTTP. The focused suite covers exact decimals/units/unknown dates in paged JSON, Unicode reconstruction, foreign/tampered handles, atomic write failures, meter categories, signed-prefix rebase and unchanged replay, ID pairing/duplicates, selective schemas, limits, stateful reads, scoped memory revisions/concurrency/rollback, strict direct calls and cache request/cost arithmetic. Windows subprocess tests require the unrestricted local execution path in this environment; sandbox timeout failures are recorded, not misreported as passes.

The pre-live checkpoint passed **170 distinct tests** ([summary](evidence/tests-20261201T134415Z/summary.json)). Kimi default/replay/guard changes then passed the affected suites; continuation and audit changes received their own final checks. **193 distinct offline tests passed across the final recorded checks**, without adding overlapping reruns:

| Suite | Passing tests |
| --- | ---: |
| C9 context/memory/cache/crash/route/budget invariants | 41 |
| C9 source-evidence audit regressions | 4 |
| C9 strict ledger/line/Windows atomic persistence | 6 |
| C8 actual MCP transports/auth/routing | 16 |
| C7 bounded loop and experiments | 50 |
| C6 tool calling/budgets | 56 |
| Chat completion | 7 |
| Chat skills | 13 |

Final complete C9 run: **51 tests in 40.353 seconds**, [log](evidence/strict-final-c9-offline.txt), including the earlier 41 core, four audit and six strict/persistence checks. [Affected C7/C6/chat summary](evidence/kimi-affected-regressions/summary.json); unchanged C8's 16 checks reuse the recorded final transport/auth pass above. Do not add the earlier 170/180 milestones to this total. The new strict provider result satisfies the gate independently; offline counts do not relabel the old false assertion.

The separate actual stress/memory, Desk chat and forced-kill demos are attributed above and in the notebook. `pip check`, Python compilation, whitespace review and focused credential-pattern review passed; no new dependencies. Changes are scoped to C9/integration/test/config/docs; `.env.example` now defaults to Kimi and the ignored local `.env` changed only public model/chat selectors with credential bytes preserved. Canonical data/indexes/model caches, C3 schema/verifier pause and earlier challenge source remain preserved.

## Remaining acceptance and local state

Provider-token flatness, actual relevant memory use, implicit caching and priced comparisons are now observed on Kimi. The fresh strict run satisfies marker retention and predeclared exact final wording; the prior failure remains historical. Stretch notes-channel retention and the code-location resource-read failure remain explicit limitations, not hidden successes.

Implementation commit `5ccde915e6dc7996f9a3a4f0e85b1f364706fbec` is pushed to origin; annotated `ch09` completion tag peels to the same tested checkpoint. This final publication-log update follows as a documentation-only commit without moving that tag. C10–15 are queued sequentially, with each plan created only on its own branch. `ch10` starts only after reviewed C9 acceptance and publication; it has not started here. Required gates and scoped review passed; the authorized non-force publication succeeded. The subsequent documentation-only branch tip can differ from the tested completion tag.

## Branch review — 2 December 2026

Reviewed context metering/compaction, exact payload handles, customer-scoped memory revision transactions and the inherited tool/MCP boundaries. Included the authorized ch05 changes: automatic ablation persistence and seven measured rows in `src/ablation_table.sqlite3`, case-insensitive transient error handling and accurate per-attempt telemetry. Native stream cleanup now preserves the original error/audit/usage on close failure. Budget ledger publication retries only bounded Windows rename locks; failed reservation publication cannot invoke a provider. The C8 draft-dedup fixture no longer needs a private index and creates its evidence directory before writes. The Kimi routing check now exercises the shipped `.env.example` through a temporary config rather than depending on a developer private `.env`.

**227 distinct tests passed:** C9 51, C8 16, C7 52, C6 56, C3 chat completion 7/chat skills 13, shared model regressions 23, evaluator persistence 9. [Consolidated local review evidence](evidence/branch-review-20261202.json). Initial private-config, missing-directory and Windows ledger-lock failures remain preserved in separate logs. No historical live result was rewritten and no new paid inference, live acceptance, tag change or C11 work was performed. This delivery is a local branch commit only; no push.

## Tool-activity propagation from Challenge 8 - 3 December 2026

Merged published `ch08` commit `5af7091`, preserving C9's context preparation,
result archiving, replay, memory and budget boundaries. The cache conflict was
resolved by retaining `reuse_cached_results`: stateful context registries still
execute repeated requests and never return stale cached notes. Actual executions
use the shared Running/result hook; legitimate reuse is labelled separately.
The existing stateful-notes test now asserts three distinct execution lifecycles.
Ordinary chat and opt-in agent/context paths keep their own dispatch semantics.

Actual checks: **233 offline tests passed** (C6 56, C7 52, C8 16, C9 51,
shared/activity 38, earlier chat completion/menu 7 and skill routing 13).
[Per-suite logs and result](evidence/tool-activity-propagation-20261203/summary.json).
Model SDK factories were blocked; local MCP traffic remained local. No paid
requests, provider/account changes, new live acceptance claim or completion-tag
movement. The separate C7 three-dependent-round live capture is recorded in its
canonical document and applies to the pushed C7 code, not this C9 integration.

Recorder compatibility follow-up: the C10 guarded trial exposed an existing
message-only callback contract. Tool lifecycle events now retain a readable
`message` alongside structured status/identity fields, including recorded-result
reuse. This prevents C9's existing validation recorders from stopping on tool
events; no model request or result semantics changed. **39 focused offline checks
passed** (38 shared/activity and the stateful context lifecycle test), overlapping
the broader 233-test result above. [Compatibility evidence](evidence/tool-activity-propagation-20261203/compat-summary.json).
No paid calls or source-data/settings changes accompanied this correction.


## Ordinary-conversation integration - 3 December 2026

Merged C8 `2b2cf2f`, preserving context capability discovery, exact result archives,
stateful cache opt-out, native replay and prompt-cache controls. The conversation
registry is inside ContextRegistry, so workflows participate in discovery rather
than bypassing it. Ordinary chat can use configured MCP/context options without
`--agent`; explicit ask still requires its existing agent option. The terminal
workflow returns its full validated completion before the native-replay size
check; full evidence and nested provider accounting are preserved.

**256 offline checks passed**: C6 56, C7 52, C8 18, C9 52, shared 58,
C3 completion 7 and C3 skills 13. This includes a new context/conversation
workflow regression with an 80KB completion, actual nested usage fixture and
no extra synthesis request. SDK factories were blocked; local MCP transports
use scripted model responses. [Actual results](evidence/unified-conversation-final-20261203/summary.json).
No new provider execution or fresh downstream live acceptance is claimed.
