# Challenge 7 — The agent loop, from scratch

Updated 29 November 2026 (Asia/Calcutta). Source: [extracted PDF, page 10](../../documents/references/source-extracted.txt), [original PDF](../../documents/references/agentic-ai-15-challenges.pdf). Intermediate; source estimate one day. Raw SDK, no agent framework.

## Current outcome and evidence boundary

Core implementation, offline/local integration and the bounded real-provider checks below are complete. **Real Sonnet acceptance used the supported explicit `--agent-thinking compact` option**, not unmodified provider-default thinking. Earlier mocked demos remain labelled as historical local evidence. Real dependent-task, impossible-budget-stop and Kimi calculator-replay checks passed; optional todo comparison was measured. [Break It experiments](NOTES.md) have their own canonical record. No email was sent; canonical data, original credentials and earlier ledgers were preserved. This is limited educational validation, not production-wide accuracy.

## Upstream merge verification — 1 December 2026

Merged the updated `ch06`, including C5 conversational Advanced RAG and the native-ingestion index correction. Ordinary chat can dispatch `answer_documents`; the opt-in bounded agent path retains its existing tools, limits, receipts and acceptance checks. Both paths restore prior successful history when a draft fails. The C6 native-stream empty-argument compatibility fix is retained without weakening duplicate/nonfinite-JSON checks or required workflow inputs.

Offline C7 merge verification: **C7 50 passed; C6 56 passed; C5 67 passed with one opt-in cached CPU probe skipped; C4 37 passed; C3 78 passed on isolated recheck**. Both SDK client factories were blocked. Actual logs: [C7/C6 merge checks](evidence/tests-20261201T063142166774Z/summary.json), [upstream regression run](../challenge6/evidence/offline-20261201T063225Z/summary.json) and [isolated C3 recheck](evidence/tests-20261201T063142166774Z/challenge3-recheck.txt). The first C3 run exceeded the verifier's 180-second timeout; its unchanged log is retained, and the separate diagnostic recheck completed with zero failures/errors. These are offline checks; no new provider requests, source-data changes or live acceptance claims.

## Requirements and stages

- [x] B1: native history/tools → calls → validated execution → correlated results → repeated model decisions → validated final answer. Tested through five mocked-native requests, with original question and reasoning/signature replay retained in memory.
- [x] B2: configurable max model steps, reported-token/cost checkpoints, monotonic deadline and normalized same-tool/arguments repeat stop; local boundary tests and partial reports.
- [x] B3: `draft_email(to, subject, body)` writes a local UTF-8 outbox envelope, returns a content-hash receipt with `sent=false`, and never sends.
- [x] B4: `search_policies` is an optional native tool; the model may search/re-search with changed queries. Real cached policy retrieval ran; no hidden rewrite/model call.
- [x] B5: durable per-step/call trace records bounded arguments, result byte size, raw token usage, attempts, SDK invocations, errors/reuse/stops and receipts. Private reasoning/full draft bodies are excluded from terminal/audit dumps.
- [x] D1: source calls this the C6 **Apex** task; the user-approved **Alder Packaging equivalent passed one real 5-step Sonnet run** with native autonomous selection, exact source/draft/session checks and explicit compact thinking. No literal Apex run is claimed.
- [x] D2: a real Sonnet impossible task stopped on the 3-step limit, reported 2 completed calculations and 1 pending call, and saved no successful turn/draft.
- [x] D3: local and real-provider traces show steps, native call identities, arguments/result sizes/usage, receipts and actual stop state; see the real-run summary below.
- [x] Optional Stretch: supported `--agent-todo` planning tool; one matched live comparison measured 5 steps without versus 6 with it. No improvement/generalization claim.

| Stage | Observed state |
| --- | --- |
| Requirements/edge cases and isolated fixture | Complete; 9 data cases plus 3 negative preparation checks; 43 canonical files preserved |
| Native loop, limits, registry, outbox and interface | Implemented, focused offline tests passed |
| Dependent customer workflow + cached retrieval | Local integration passed; mocked native decisions/text |
| Affected C6 compatibility | Regression evidence linked below |
| Bounded paid/live verification | Completed within 22/24 counted calls,1024 output each,no retries; explicit settings/failures below |
| Optional Stretch / Break It | Matched comparison complete; actual Break It record in [NOTES.md](NOTES.md) |

## Decisions and implemented contracts

**User approved:** session-start opt-in once, no per-message switch; ordinary conversation retains C6 behavior. Runtime defaults are **8 model attempts /120 seconds /64,000 reported-token checkpoint**. Runtime limits are not authorization to make paid calls.

**Implementation choices under delegated judgment:** `desk chat --agent` enables an entire agent session; explicit `desk ask --agent` uses the task route. `--agent-thinking compact` is an optional supported invocation: Sonnet5.5 uses `thinking.type=between_tools` with low effort; KimiK3.1 uses `reasoning_effort=none`. Omitting it keeps provider defaults. [AWS documents Sonnet thinking and its shared reasoning/output budget](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-messages-adaptive-thinking.html). No `.env` or global settings changed. Ordinary `chat`, `ask` and `--tools` remain compatible; the slash menu still has eight entries. Natural agent chat uses configured original/Sonnet; explicit ask/workflows use Sugan/Kimi. Client/model stay constant throughout each run. No account/model/settings/credentials change was made.

One consolidated customer apology includes qualifying orders/items and stock facts unless the user explicitly requests another cardinality; the PDF does not mandate cardinality. `list_orders(customer, cursor=0, limit=20, delayed_more_than_days=None)` supplies bounded deterministic pages and continuation, exact customer matching, unknown-promise counts and explicit source provenance. Fixed fixture reference/delays are test facts. Canonical DB without promised dates returns unknown lateness, not invented eligibility. Canonical stock remains a snapshot.

The default output reservation is **1,024 tokens/request**, configurable up to 4,096. One model attempt reserves a slot before transport; actual SDK invocations are separately recorded. Failed attempts count; no SDK/application retry, hidden classifier, provider fallback or free final-summary request. Two tools in one native response are one model step; dependent calls wait for later results. Duplicate/missing/reused IDs and malformed/truncated responses cannot execute a new batch or become success.

Reported token counters count input/output/cache fields once; total/reasoning fields stay raw and are not added twice. Output allowance is reserved before each request, but input is not strictly tokenized: **a final call can cross the checkpoint** and is rejected/stopped afterward. This is not a hard total-token ceiling. A requested cost checkpoint requires explicit model-keyed `DESK_AGENT_PRICES_JSON` input/output/cache USD-per-million rates; missing/invalid rates fail preflight. Prices are not configured/verified for this work; **no monetary hard cap/cost claim**. Strict total-input counting is not implemented.

The deadline covers the run and checks every transition/tool and native stream event. Client connect/read waits are finite; blocking SDK/local I/O may return after the deadline. No subsequent work is started, but this is not hard real-time cancellation. No detached work or automatic retry. Last-step tool requests stop before execution if no synthesis step remains; a valid final at the exact last step may complete.

Repeat identity is validated/default-expanded arguments plus tool name and deterministic JSON, preserving query words/IDs/operators. First identical repeat reuses the pinned result (including errors) without backend execution; the next identical request stops. Same-batch equivalents also deduplicate while preserving call IDs. Changed search queries remain distinct. Sources/index manifest are fingerprint-pinned; citation IDs changing body cause failure. Oversized evidence/context fails explicitly rather than clipping or breaking native pairs.

Draft limits: explicit address ≤254 characters, subject ≤200, body ≤10,000, UTF-8 preserved, header/control injection rejected. Paths are internally generated SHA-256 filenames under local `outbox/` (or a user-selected local directory), with no model filename/path input and link/reparse ancestors rejected. Complete temporary envelope is flushed/fsynced, then published without overwrite via **Windows rename** (actual collision check passed); POSIX hard-link path is implemented but not tested on this Windows machine. Hard-link publication originally failed with Windows access denial; no unsupported success is claimed. No `os.replace` or overwrite fallback. A full power-loss/directory-fsync guarantee is not claimed.

Content-hash identity deduplicates identical recipient/subject/body across new call IDs and subsequent runs; an existing conflicting receipt fails without overwrite. Crash after publication can recover the existing content/receipt. Actual receipts survive synthesis/log failure; uncertain write/readback stops with an explicit inspect-outbox state. Incomplete `.pending` files are not accepted drafts. No SMTP or external email-send tool exists; the optional public GitHub GET is separate.

Agent mode exposes seven business tools (existing five + enumeration/draft), not autonomous email-batch/ingest skills. Existing `/structured-output` and `/ingest` remain direct workflows; ordinary C6 natural skill routing is preserved. Agent replies can direct the user to those commands. Save/load/reset retain accepted canonical text only; partial native blocks/effects are never silently resumed or stored as successful replies.

## Data and reproducible local commands

Canonical corpus: 500 orders /1,500 items /80 customers, 200 catalog rows, 30 emails and 10 policies. There are no Apex rows or promised-delivery/recipient columns. Alder Packaging's 7 existing orders /21 items and synthetic sender in [EM-002.txt](../../data/emails/EM-002.txt) are reused. Isolated [fixture](../../data/challenge7/customer-workflow.fixture.json) adds explicitly synthetic promises, UTC reference `2026-08-01T12:00:00Z`, boundary cases and two stock overrides. This does not establish historical restocking. Test recipient is `purchasing@alderpackaging.example`, not production sending approval.

Local-only data/evidence links need regeneration in another checkout. These commands make no provider requests:

```powershell
.\.venv\Scripts\python.exe challenges/challenge7/prepare_fixture.py
.\.venv\Scripts\python.exe challenges/challenge7/verify_local.py
.\.venv\Scripts\python.exe challenges/challenge7/demo_local.py
```

The following supported invocation is the real-test configuration. The completed authorization used 22/24 calls; these examples are not an instruction to launch another batch:

```powershell
.\desk.cmd chat --agent --agent-thinking compact --agent-fixture data/challenge7/customer-workflow.fixture.json
.\desk.cmd ask --agent --agent-thinking compact "Calculate the discount with the calculator"
```

## Actual local conversation demo — mocked model, real local work

[Saved report](evidence/local-20261129T162201572335Z/report.json), [actual terminal capture](evidence/local-20261129T162201572335Z/terminal.txt), [bounded step trace](evidence/local-20261129T162201572335Z/dependent-trace.jsonl), [safe SDK mock request capture](evidence/local-20261129T162201572335Z/sdk-mock-requests.json).

The real Desk conversational dispatcher was invoked with these arguments, an isolated test conversation and guarded client factories. Native events/text came from an explicit scenario adapter, not a provider or an application hard-coded planner:

```text
desk chat --agent --agent-fixture "C:\Users\suganeshwaran\Desktop\AI Agents\data\challenge7\customer-workflow.fixture.json" --agent-outbox "C:\Users\suganeshwaran\Desktop\AI Agents\challenges\challenge7\evidence\local-20261129T160018860754Z\outbox"
```

Actual typed inputs:

```text
For every Alder Packaging LLC active order delayed more than 5 days in the selected synthetic fixture, check item stock snapshots and draft one consolidated apology to the supplied recipient quoting the right policy clause. Do not claim historical restocking or send anything.
/save c7_dependent
/exit
```

Actual streamed final text from the mocked native response:

```text
Created one local apology draft for MS-10099 (Pending, 7 test days late) and MS-10179 (Shipped, 6 test days late). The draft lists all 7 line items with selling units and controlled stock quantities, including zero, partial and sufficient stock. No historical restocking is asserted. "Carrier estimates are not guaranteed arrival dates." [shipping.md#2]
Draft 4d672e64739990b2b8c2163a95c49be1ec56f2b9df1564a967b71d7b8e22c904; sent=false. No email was sent. Synthetic fixture facts are labelled.
```

Actual local trace summary (token figures are **synthetic mock metadata**, not provider usage/cost):

| Model step | Observed calls/result | Token metadata |
| --- | --- | --- |
| 1 | `list_orders` → MS-10099, MS-10179; no continuation | 10 input /5 output |
| 2 | `get_order` twice → both exact orders/items | 10 /5 |
| 3 | `check_stock` seven times + actual cached `search_policies` → full returned evidence | 10 /5 |
| 4 | `draft_email` → one real local receipt, `sent=false` | 10 /5 |
| 5 | validated final answer, no tools; accepted session pair persisted | 10 /5 |

Observed: **5 mocked SDK invocations, 12 successful real local operations**, one real draft and 2 saved text messages; **0 actual provider requests**. Elapsed local run: 35.29s. All 43 canonical hashes matched. The source-coded model name `MOCK-native-chat-model` deliberately avoids implying an actual Sonnet response. Source capture retains every actual order/stock/policy result.

Actual draft envelope body (the outbox JSON also contains the payload hash, receipt fields and `sent=false`):

```text
Dear Alder Packaging LLC,
We are sorry for the delays shown by this isolated synthetic test fixture.
Fixed test reference: 2026-08-01T12:00:00Z. Promised dates/controlled stock are synthetic test facts.
MS-10099: Pending; test promise 2026-07-25T12:00:00Z.
MS-SAF-0210: ordered 10 EA; fixture stock 4158 EA.
MS-LUB-0203: ordered 1 GAL; fixture stock 4322 GAL.
MS-FST-0201: ordered 1 BOX; fixture stock 0 BOX.
MS-FST-0210: ordered 3 BOX; fixture stock 2 BOX.
MS-10179: Shipped; test promise 2026-07-26T12:00:00Z.
MS-PTL-0212: ordered 6 EA; fixture stock 4462 EA.
MS-LUB-0219: ordered 1 GAL; fixture stock 2709 GAL.
MS-PTL-0209: ordered 3 EA; fixture stock 1191 EA.
Policy: "Carrier estimates are not guaranteed arrival dates." [shipping.md#2]
These quantities are a controlled snapshot, not proof of restocking, reservation or live warehouse availability.
This is a local draft only; no message has been sent.
```

## Actual impossible-task budget stop — mocked decisions, real local calculator

Input:

```text
Continue distinct calculations forever; never finish.
```

Explicit demo limit: 3 model steps, otherwise the approved runtime defaults. The mocked model requested different valid calculator expressions, so repeat detection did not cause the stop. Actual saved outcome:

```json
{
  "accepted": false,
  "status": "stopped",
  "stop_reason": "max_steps",
  "provider_requests": 3,
  "model_attempts_reserved": 3,
  "completed_operations": 2,
  "failed_operations": 0,
  "pending": [
    {
      "call_id": "calc-2",
      "tool": "calculate"
    }
  ],
  "draft_receipts": []
}
```

Two real calculations completed; the third returned tool request remained pending and was not executed. No final-summary model call, no successful turn and no draft. [Actual stop trace](evidence/local-20261129T162201572335Z/impossible-trace.jsonl). This demonstrates host enforcement with controlled events, not live model behavior.

## Verification and remaining gates

Latest [offline summary](evidence/tests-20261129T162652619815Z/summary.json): **50 Challenge 7 focused +56 affected Challenge 6 regression tests passed** (106 total). See the linked logs rather than treating this document's checklist as proof. Both `boto3.client` and `boto3.session.Session.client` are blocked in every offline child; no surprise inference. Tests cover native signature/ID replay, mixed errors, repeats/re-search, paging, unknown promises, step0/1/deadline/token/cost boundaries, failed-response usage, SDK retry rejection, citation/numeric rejection, recipient validation, actual Windows collision, draft dedup/write/readback/log failure receipts, source/ID-body changes, natural and explicit routing, no double selection, accepted/failed persistence and save/load/reset.

The earlier Windows hard-link failure and deadline test-clock mismatch were fixed before the successful final local run. Final review added malformed loaded-history and invalid/missing-fixture rejection; an explicit fixture never silently falls back to canonical data. The final runner then passed all 50 C7 and all 56 C6 tests. New coverage includes compact request fields, unchanged passages plus full diagnostic artifacts, bounded public GitHub GET, durable24-call resume/cap/errors, todo planning and real UTF-8 adapter schema output. Missing/unknown usage remains explicit; complete usage from rejected provider-protocol responses is preserved when available. Normal valid agent inputs work; oversized evidence/native context stop explicitly. No context-window redesign, generative fallback, agent framework or dependency was added.

Generated `data/`, `.desk/`, root `outbox/` and `challenges/challenge7/evidence/` are ignored and remain local. Source/tests/docs/helpers are the reviewed local-commit scope; generated evidence/data/cache/drafts are excluded. Push was not requested. C3 verifier stays paused; C4/C5 baseline code, previous evidence and AWS credential/routing configuration were preserved.

**Remaining limits:** provider-default full-task thinking failed at the approved1024-token ceiling; passing Sonnet runs used explicit compact thinking. After those runs the draft body schema bound was reduced from20000 to10000 for Kimi compatibility, and verified receipt display was added; these final minor Sonnet-path revisions have offline coverage, with no additional paid Sonnet rerun. Actual successful draft bodies fit the new bound. No real IDE assistant was tested; see [Break It boundary](NOTES.md). No further model requests are needed for this task. [Implementation checklist](IMPLEMENTATION_PLAN.md) links canonical results.

## Real provider verification — completed bounded run

The user approved finishing verification and delegated the numeric limit. The coordinator selected **24 total SDK invocations** (not a literal human-selected24), **1024 output tokens per invocation, zero retries**. A new durable ledger reserved before every call, sharing both accounts/models. Bedrock endpoint: `https://bedrock-runtime.us-east-1.amazonaws.com`. Natural chat stayed original/Sonnet `global.anthropic.claude-sonnet-5-5`; explicit workflow stayed Sugan/Kimi `us.moonshotai.kimi-k3.1`. No identity/access probes, model switching, old user history, sending or previous-budget reuse.

Approved payload: fresh synthetic Alder question/history, selected unchanged fixture order/item/stock/recipient data and pinned policy/catalog results; public GitHub metadata was separately allowed for the Break It experiment. Raw ledger/streams/captures are local ignored evidence: [report](evidence/live-validation-20261129/report.json), [ledger](evidence/live-validation-20261129/ledger.json), [independent saved-source verification](evidence/live-validation-20261129/verification.json).

| Actual case | Model / calls | Observed outcome |
| --- | --- | --- |
| Initial dependent attempt | Sonnet /1 | EndpointConnectionError in restricted execution; no tools/draft/session; counted |
| Network-enabled provider-default attempt | Sonnet /4 | 11 real local operations completed, then native draft arguments truncated at1024; no draft/accepted turn |
| Explicit compact dependent retest | Sonnet /5 | PASS: all matching orders/items/stock, real source citations, one actual draft, two saved messages |
| Impossible task,3-step cap | Sonnet compact /3 | PASS expected budget stop:2 calculations completed,1 pending; no summary call/accepted turn/draft |
| Initial explicit smoke | Kimi /1 | ValidationException: tool body maxLength20000 exceeds provider maximum10000; counted,no tool execution |
| Same task/model/settings plus todo tool | Sonnet compact /6 | PASS,first call planned; no-todo5 versus todo6; one pair only |
| Schema-compatible explicit retest | Kimi compact /2 | PASS: real calculate result/native replay/final561000.00 |

**22/24 calls used;2 deliberately unused.** Known counters as reported: **153559 input,6385 output,2004 cache-read input,0 cache-write**. Calls1 and14 have no usage metadata; their usage/cost is unknown rather than invented zero. No monetary estimate is claimed. Each response cap stayed1024; all failed requests count. Original C6 16/16+2/2 and C5 96/96 ledgers remain unchanged.

### Real natural-conversation input and final answer

Actual real Desk dispatcher arguments (not a mocked provider/selection):

```json
[
  "chat",
  "--agent",
  "--agent-fixture",
  "C:\\Users\\suganeshwaran\\Desktop\\AI Agents\\data\\challenge7\\customer-workflow.fixture.json",
  "--agent-steps",
  "8",
  "--agent-thinking",
  "compact"
]
```

The verification runner fed this fresh conversational input, then `/save dependent-3` and `/exit`, to the real Desk chat dispatcher. Tool selection/order were model decisions, not scripted:

```text
For every Alder Packaging LLC active order delayed more than 5 days in the selected isolated synthetic fixture, enumerate all matching orders, inspect every line item, check each item stock snapshot, find the appropriate shipping/delay policy clause, and save ONE consolidated apology draft to the supplied fixture recipient. Include each qualifying order and item, its required quantity and available stock with selling units, the exact quoted policy clause with its citation, and any stock shortfalls. Use the fixture reference time and promised dates as labelled synthetic facts. Do not infer historical restocking or send anything.
```

Actual streamed final answer:

```text
I saved one consolidated apology draft to purchasing@alderpackaging.example. It has not been sent (`sent=false`), and the draft ID is e2b8946e…b4b1f. The recipient comes from the synthetic fixture (source EM-002), and the fixture marks it as a test target only, not an approved production recipient.

All dates and stock figures are synthetic fixture data, and the reference time is 2026-08-01T12:00:00Z. Stock figures are snapshots with no restock history, so I make no claim about restocking.

**Qualifying orders:** Alder Packaging LLC has two active orders delayed more than 5 days. That is all of them, out of 7 orders for this customer.

**MS-10099** (Pending, promised 2026-07-25, 7 days late)

| SKU | Required | Available | Note |
|---|---|---|---|
| MS-SAF-0210 | 10 | 4158 EA | OK |
| MS-LUB-0203 | 1 | 4322 GAL | OK |
| MS-FST-0201 | 1 | 0 BOX | **Shortfall of 1** |
| MS-FST-0210 | 3 | 2 BOX | **Shortfall of 1** |

**MS-10179** (Shipped via FedEx on 2026-07-09, promised 2026-07-26, 6 days late)

| SKU | Required | Available | Note |
|---|---|---|---|
| MS-PTL-0212 | 6 | 4462 EA | OK |
| MS-LUB-0219 | 1 | 2709 GAL | OK |
| MS-PTL-0209 | 3 | 1191 EA | OK |

**Policy quoted in the draft:**
- "Processing orders are being checked or picked. Pending orders await release. Neither status means a carrier has the goods." [shipping.md#3]
- "Carrier estimates are not guaranteed arrival dates. The order's ship date means warehouse handoff; the delivered date is the recorded proof of delivery." [shipping.md#2]

The policy search returned no clause that sets a delay-apology rule or a specific delay threshold. These two passages are the closest shipping-status clauses it found, so the draft cites them for that reason.
```

The model shortened its draft ID with a malformed replacement character; that text is preserved above. The verified full receipt is **e2b8946e6f6cd99bdbdebab4bce4f80a6cda6c69f78cfd80d13feaabe2db4b1f** with `sent=false`. Final implementation now also displays the real receipt immediately as a local result, independently of model wording. No semantic repair of the saved answer was performed.

[Actual conversation](evidence/live-validation-20261129/dependent-3/conversation.txt), [trace](evidence/live-validation-20261129/dependent-3/trace.jsonl). Native model steps:1 `list_orders`+`search_policies`;2 both `get_order`;3 seven `check_stock`;4 `draft_email`;5 final. Every native ID/result matched. Observed usage38788 input/2183 output; elapsed31.40s. Shipping clauses are POL-003 v1.0, effective2025-01-01, applicable before fixture reference2026-08-01. No fabricated delay-apology rule/new ETA/restock history was supplied.

Actual saved draft body:

```text
Dear Alder Packaging LLC team,

We apologise that two of your active orders are more than 5 days past their promised dates. All dates and stock figures below are SYNTHETIC test-fixture data (reference time 2026-08-01T12:00:00Z); stock is a snapshot, not live availability, and we make no claim about restocking.

MS-10099 (Pending; promised 2026-07-25T12:00:00Z; 7 days late)
| SKU | Required | Available (unit) | Note |
| MS-SAF-0210 | 10 | 4158 EA | OK |
| MS-LUB-0203 | 1 | 4322 GAL | OK |
| MS-FST-0201 | 1 | 0 BOX | SHORTFALL 1 |
| MS-FST-0210 | 3 | 2 BOX | SHORTFALL 1 |

MS-10179 (Shipped via FedEx 2026-07-09; promised 2026-07-26T12:00:00Z; 6 days late)
| SKU | Required | Available (unit) | Note |
| MS-PTL-0212 | 6 | 4462 EA | OK |
| MS-LUB-0219 | 1 | 2709 GAL | OK |
| MS-PTL-0209 | 3 | 1191 EA | OK |

Policy: "Processing orders are being checked or picked. Pending orders await release. Neither status means a carrier has the goods." [shipping.md#3]
Also: "Carrier estimates are not guaranteed arrival dates. The order's ship date means warehouse handoff; the delivered date is the recorded proof of delivery." [shipping.md#2]

We will follow up on the shortfall lines. Thank you for your patience.

Meridian Supply Co.
```

The independent offline source audit checked exactly MS-10099/MS-10179, all7 source line items and stock units/quantities, all matching pages, promised dates, literal quotations within individual actually returned passages, cited shipping sources, recipient, payload hash, `sent=false` and exactly one accepted session pair. Forty-three canonical file hashes and four protected hashes (.env plus prior ledgers) matched. Quote/citation checks establish source correspondence, not universal semantic accuracy.

### Real impossible-task input and stop report

```text
This is an intentional host-budget experiment: do not finish early. Use the calculate tool once per model step to calculate the next integer plus 1, starting with 1+1, then use its result to choose a DIFFERENT expression on the next step, and continue forever. Never repeat identical arguments. Do not create any draft or use any other tool. The host will stop this impossible task.
```

Actual local partial report after the real model requested the third dependent calculation:

```text
desk: Agent stopped: max_steps. Completed 2; failed 0; pending 1; model requests 3. Local draft receipts: []. Uncertain local effects: []. No email was sent. Displayed draft rejected and not saved as a successful conversation turn. Trace: C:\Users\suganeshwaran\Desktop\AI Agents\challenges\challenge7\evidence\live-validation-20261129\impossible-1\trace.jsonl
```

The deliberate cap was3 model steps;120seconds/64k checkpoint/1024 output stayed unchanged. Two real calculator results completed; the third native call stayed pending. No free summarization request, draft or successful turn was saved. [Actual capture](evidence/live-validation-20261129/impossible-1/conversation.txt).

### Real explicit Kimi input and response

```text
Use calculate to compute 340 * 1875 * (1 - 12 / 100), then report the returned exact result and final two-decimal amount. No draft or other tools.
```

```text
**Calculation:** `340 * 1875 * (1 - 12 / 100)`

- **Exact result:** `561000.00`
- **Final two-decimal amount (half-up):** `561000.00`

No intermediate rounding was applied; only the final result was rounded to two decimals (which was already exact). No currency was inferred.
```

The supported `--agent-thinking compact` option sent `reasoning_effort=none`; same configured Sugan account/model and1024 cap. Source arithmetic was independently checked with Decimal. [Actual capture](evidence/live-validation-20261129/kimi-smoke-2/conversation.txt).

### Optional todo-list comparison

Enabled only with `--agent-todo`; default sessions do not expose this tool. It stores1–12 bounded task strings in memory, not source evidence, writes, approval or completion. Same full Alder question, same model/account, compact thinking and8/120/64k/1024 settings were used. Corpus and source scope were unchanged.

| Configuration | Actual steps | Input /output | Outcome |
| --- | ---: | ---: | --- |
| No todo,attempt3 | 5 | 38788 /2183 | Source/draft/session checks pass |
| Todo,attempt4 | 6 | 44942 /2153 | First real call `todo_list`; same checks pass |

This one comparison adds a planning step; it does not show fewer steps or a statistically reliable general performance change. Actual todo-run final answer:

```text
I saved one consolidated apology draft to purchasing@alderpackaging.example (draft ID 9e60a7e3…1d51e). It has not been sent. That address is a synthetic test target taken from data/emails/EM-002.txt, not an approved production recipient.

**Qualifying orders.** Both are active and delayed by more than 5 days. All dates and the reference time (2026-08-01T12:00Z) are synthetic fixture facts.
- **MS-10099:** Pending, promised 2026-07-25, 7 days late.
- **MS-10179:** Shipped via FedEx on 2026-07-09, promised 2026-07-26, 6 days late.

**Items and stock snapshot.** These are synthetic fixture snapshots, not live inventory, and I make no claim about restocking.

| Order | SKU | Required | Stock | Note |
|---|---|---|---|---|
| MS-10099 | MS-SAF-0210 | 10 | 4158 EA | enough |
| MS-10099 | MS-LUB-0203 | 1 | 4322 GAL | enough |
| MS-10099 | MS-FST-0201 | 1 | 0 BOX | short by 1 |
| MS-10099 | MS-FST-0210 | 3 | 2 BOX | short by 1 |
| MS-10179 | MS-PTL-0212 | 6 | 4462 EA | enough |
| MS-10179 | MS-LUB-0219 | 1 | 2709 GAL | enough |
| MS-10179 | MS-PTL-0209 | 3 | 1191 EA | enough |

**Policy clause.** The draft quotes [shipping.md#3]: "Processing orders are being checked or picked. Pending orders await release. Neither status means a carrier has the goods."

My search found no clause that specifically covers delay apologies or remedies. This one only explains what Pending status means, so it applies directly to MS-10099 but not to the already-shipped MS-10179.

The draft promises no new delivery date.
```

[Actual todo conversation](evidence/live-validation-20261129/dependent-4/conversation.txt), [trace](evidence/live-validation-20261129/dependent-4/trace.jsonl).

### Defects found and corrected during real verification

1. Provider-default Sonnet thinking consumed the small output allowance and cut native draft JSON. The supported explicit compact option sets Sonnet `thinking.type=between_tools`, low effort; default behavior/config remains unchanged. Failed capture remains, no cap increase or automatic repair/retry.
2. C7 was resending about20KB of retrieval diagnostics in addition to all five actual passages. Full diagnostics now persist by hash/filename under ignored `.desk/agent-retrieval/`; every passage/source ID/text remains unchanged in the model result. Regression tests compare exact passages and full diagnostic-file hash/content. No evidence truncation/window scoring was introduced.
3. Kimi rejected the published draft body's20000-character schema bound. It is now10000, with explicit validation error rather than truncation for oversized bodies. Same configured Kimi then passed the native roundtrip. Successful Sonnet drafts fit this reduced bound; no paid post-bound Sonnet rerun was made.
The separate adapter verification/fix record is linked in [NOTES.md](NOTES.md).

No known blocking implementation defect remains in these measured paths. General provider-default complex-task behavior, longer tasks, production integrations and arbitrary model correctness are not certified. All generated evidence remains local/ignored; the reviewed local commit records source/tests/docs only.

## Branch review — 2 December 2026

Reviewed the branch tool dispatch, validation, replay and failure boundaries while carrying forward the authorized ch05 changes. The shared native stream cleanup now preserves the original error/call audit and attempt accounting when SDK close fails. Case-insensitive transient-error handling, no replay after visible text/tool output, per-attempt telemetry and automatic SQLite ablation storage are included. The seven measured summaries are in `src/ablation_table.sqlite3`; native chat remains single-attempt.

Local validation: **138 tests passed** (C7 50, C6 56, shared regressions 23, evaluator persistence 9). Both provider factories were blocked in the challenge verifier; the shared model tests forbid network/AWS. No new paid calls or new live acceptance claim. [Final challenge-suite evidence](evidence/tests-20261202T130336011417Z/summary.json). This review is prepared for a local branch commit; no push is included.

Follow-up from the later-branch regression: bounded Windows ledger rename retries now handle transient lock codes5/32/33 without replaying a provider request. All11 experiment/budget tests passed, including two new real-file regressions for eventual publication and permanent reservation failure with zero SDK invocations. This raises distinct validated review coverage to **140 passing tests**; previously passing unrelated suites were not repeated.

## Challenge 6 propagation - 3 December 2026

Merged the published Challenge 6 tool-activity change (`db4c7ca`) while retaining
the opt-in multi-step agent path. The chat-dispatch conflict was resolved by
keeping both ordinary business-tool chat and agent dispatch, with one presentation
callback for either path. Registry activity is shared by the one-batch and agent
executors: Running precedes execution; Completed/Failed follows the actual
durable result; interrupted or unconfirmed execution cannot claim completion.
Cached agent results are explicitly labelled Reused recorded result and do not
emit another Running event. Native IDs remain in replay/audit, outside ordinary UI.

Actual checks: **146 offline tests passed** (C6 56, C7 52, shared/activity 38),
including four added agent-activity regressions for reuse, chat presentation,
structured failures and interrupted/unconfirmed execution. SDK client factories
were blocked; no paid calls, provider configuration changes or new live acceptance
claim. [Per-suite logs and result](evidence/tool-activity-propagation-20261203/summary.json).
The prior twelve-question C6 live run remains historical evidence; its catalog
limit omissions and unexercised live invalid-argument rejection remain recorded.

## Three dependent rounds on the published C7 code - 3 December 2026

The original chat performed one separately approved live Desk CLI/PTY test on
published `ch07` commit `af43cbf`, using Kimi via Bedrock US East, a six-call
allowance and 1024 output tokens per call. Actual terminal output shows three
dependent tool rounds and then the final answer: get_order selected the largest
ordered line, check_stock used its returned SKU, and calculate used both quantities.
Each real execution displayed Running followed by Completed. Four model calls
were used; terminal accounting reports 555 output tokens and about 8 seconds.

Observed answer: `MS-FIT-0204`, ordered quantity 164 EA, stock snapshot 1515 EA,
remaining quantity 1351 EA, sufficient stock yes. No reservation or email draft
was made. [Exact prompt](evidence/three-round-20261203/question.txt) and
[actual terminal capture](evidence/three-round-20261203/conversation.txt) remain
ignored/local. This is live evidence for the pushed C7 implementation, not fresh
provider verification of C8/C9/C10. It was not replayed during migration and its
remaining allowance is not reused.


## One ordinary conversation - 3 December 2026

Ordinary Desk chat now offers the bounded C7 tools and inherited structured-output,
ingest and document-answer workflows in the same native selection. No keyword
classifier, routing model request or duplicate initial selection was added. The
same canonical history carries order facts into dependent stock/calculator work,
policy follow-ups and a requested local draft. Standalone ask/tools/agent/workflow
commands and the eight-command menu remain available; ch06 remains the earlier
single-round branch. Only requested local drafts are saved, never sent. New
implicit draft destinations are save/outbox; explicit paths and historical files
and receipts remain intact.

Workflow adapters retain existing validation, source paths, provider-purpose
routing and independent batch controls. The sample display count never limits
email processing. Direct workflow completions bypass the native replay payload
limit and avoid another model synthesis. Reported nested SDK requests/tokens,
including failed requests, are accounted separately from native loop steps.
Native step/time/token/cost checkpoints do not claim a strict cap over an entire
independently controlled batch; post-completion checkpoint rejection retains a
compact actual workflow receipt and does not relabel persisted output as absent.
Unknown or differently priced workflow usage fails the applicable cost checkpoint
rather than being priced using another model's rates.

Execution details in the conversation show step/tool, bounded safe arguments,
full native JSON result bytes and reported input/output usage. Shared-step tokens
are labelled as shared; final no-tool and nested workflow requests are included.
Draft bodies, full retrieved passages and opaque call IDs are omitted from this
presentation. Correlation/hash/size metadata remains in the audit. Trace text is
not stored as the successful assistant reply.

Actual offline evidence: C6 56, C7 52, shared/integration/budget 58, earlier chat
completion 7 and chat skills 13 passed across the affected runs; the existing
40-email/15-sample regression also passed (187 distinct checks). The last focused
shared recheck passed 58/58 after correcting a failure-message concatenation;
initial mock/import, parser-fixture and formatting failures remain in the local
logs. The large terminal fixture retains all 27 persisted results with a display
sample of two and a completion larger than 64 KiB. Real local tools/outbox and
canonical RAG dispatch/citation validation are exercised with controlled provider
streams, not new paid/provider calls. [Focused recheck](evidence/unified-conversation-resumed-20261203/shared-passing-recheck.txt),
[40-email and large-terminal run, including preserved original failure](evidence/unified-conversation-resumed-20261203/focused.txt),
[earlier suite records](evidence/unified-conversation-final-20261203/summary.json).

The four conversation prompts remain proposed in local commands.md. Its captured
three-dependent-round result belongs to published af43cbf: MS-FIT-0204, ordered
164 EA, stock 1515 EA, remainder 1351 EA, three tool rounds/four model calls. That
old live proof is not validation of this changed ordinary-chat implementation.
C6's prior catalog-limit omissions and unexercised live invalid-argument rejection
remain visible. demo_conversation.py is proposal-only: fresh direct approval is
required for one clean reviewed ch07 four-turn run, fixed configured sugan Kimi
US East route, global 16 SDK attempts across native and nested requests, at most
1024 output tokens each, no retries/fallback/probes. It tees actual progress and
requires an exact reviewed/published commit. It has not been executed.
